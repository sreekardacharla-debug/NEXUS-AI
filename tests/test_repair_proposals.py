import sqlite3, tempfile, unittest
from contextlib import contextmanager, closing
from pathlib import Path
from unittest.mock import patch
from fastapi import HTTPException
from app import main
from app.models import RepairProposalCreate

class RepairProposalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        self.db_path = self.root / 'test.db'
        with closing(sqlite3.connect(self.db_path)) as c:
            c.executescript('''CREATE TABLE repair_proposals(id TEXT PRIMARY KEY,path TEXT,proposed_content TEXT,original_sha256 TEXT,original_size INTEGER,status TEXT,summary TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP,updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE tool_audit(id INTEGER PRIMARY KEY,request_id TEXT,action TEXT,path TEXT,status TEXT,detail TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);''')
            c.commit()
        @contextmanager
        def test_db():
            c=sqlite3.connect(self.db_path); c.row_factory=sqlite3.Row
            try: yield c; c.commit()
            finally: c.close()
        self.patches=[patch('app.main.db',test_db),patch('app.main.workspace_root',lambda:self.root),patch('app.main.safe_workspace_path',lambda p:(self.root/p).resolve())]
        for p in self.patches: p.start()
    def tearDown(self):
        for p in reversed(self.patches): p.stop()
        self.tmp.cleanup()
    def test_proposal_is_previewed_but_not_applied_until_approval(self):
        target=self.root/'app.py'; target.write_text('value = 1\n')
        proposal=main.create_repair_proposal(RepairProposalCreate(path='app.py',content='value = 2\n',summary='Fix value'))
        self.assertEqual(proposal['status'],'pending_approval'); self.assertIn('-value = 1',proposal['diff'])
        self.assertEqual(target.read_text(),'value = 1\n')
        result=main.approve_repair_proposal(proposal['id'])
        self.assertTrue(result['applied']); self.assertEqual(target.read_text(),'value = 2\n')
    def test_stale_target_is_not_overwritten(self):
        target=self.root/'app.py'; target.write_text('value = 1\n')
        proposal=main.create_repair_proposal(RepairProposalCreate(path='app.py',content='value = 2\n',summary='Fix value'))
        target.write_text('value = 3\n')
        with self.assertRaises(HTTPException) as err: main.approve_repair_proposal(proposal['id'])
        self.assertEqual(err.exception.status_code,409); self.assertEqual(target.read_text(),'value = 3\n')
    def test_missing_target_cannot_be_proposed(self):
        with self.assertRaises(HTTPException) as err:
            main.create_repair_proposal(RepairProposalCreate(path='missing.py',content='x=1',summary='Add fix'))
        self.assertEqual(err.exception.status_code,404)

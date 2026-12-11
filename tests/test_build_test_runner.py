import json, sqlite3, tempfile, unittest
from contextlib import contextmanager, closing
from pathlib import Path
from unittest.mock import patch
from fastapi import HTTPException
from app import main

class BuildTestRunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name); self.db_path = self.root/'test.db'
        with closing(sqlite3.connect(self.db_path)) as c:
            c.executescript('''CREATE TABLE build_test_runs(id TEXT PRIMARY KEY,project_path TEXT,status TEXT,result_json TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP,updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE tool_audit(id INTEGER PRIMARY KEY,request_id TEXT,action TEXT,path TEXT,status TEXT,detail TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);''')
            c.commit()
        @contextmanager
        def test_db():
            c=sqlite3.connect(self.db_path); c.row_factory=sqlite3.Row
            try: yield c; c.commit()
            finally: c.close()
        self.patches=[patch('app.main.db',test_db),patch('app.main.safe_workspace_path',lambda p:(self.root/p).resolve())]
        for p in self.patches: p.start()
        (self.root/'tests').mkdir(); (self.root/'tests'/'test_sample.py').write_text('import unittest\nclass T(unittest.TestCase):\n def test_ok(self): self.assertEqual(2, 1+1)\n')
    def tearDown(self):
        for p in reversed(self.patches): p.stop()
        self.tmp.cleanup()
    def test_creation_requires_approval_and_does_not_execute(self):
        result=main.create_build_test_run({'path':'.'})
        self.assertEqual(result['status'],'pending_approval'); self.assertFalse(result['execution'])
        with closing(sqlite3.connect(self.db_path)) as c:
            self.assertEqual(c.execute('select status from build_test_runs').fetchone()[0],'pending_approval')
    def test_approved_run_executes_only_test_discovery_in_copy(self):
        result=main.create_build_test_run({'path':'.'})
        executed=main.approve_build_test_run(result['id'])
        self.assertEqual(executed['status'],'passed'); self.assertGreaterEqual(executed['files_copied'],1)
        self.assertIn('test_ok',executed['output'])
    def test_deny_prevents_execution(self):
        result=main.create_build_test_run({'path':'.'})
        denied=main.deny_build_test_run(result['id'])
        self.assertEqual(denied['status'],'denied'); self.assertFalse(denied['execution'])
        with self.assertRaises(HTTPException): main.approve_build_test_run(result['id'])
    def test_missing_tests_directory_rejected(self):
        (self.root/'tests').rename(self.root/'oldtests')
        with self.assertRaises(HTTPException) as err: main.create_build_test_run({'path':'.'})
        self.assertEqual(err.exception.status_code,400)

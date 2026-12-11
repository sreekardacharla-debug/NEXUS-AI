import contextlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.main import _record_team_escalation


class TeamEscalationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'team.sqlite'
        with contextlib.closing(sqlite3.connect(self.path)) as c, c:
            c.execute('''CREATE TABLE team_handoffs (
                id TEXT PRIMARY KEY, run_id TEXT NOT NULL, from_task TEXT, to_task TEXT,
                from_agent TEXT, to_agent TEXT, handoff_type TEXT NOT NULL,
                summary TEXT NOT NULL, payload_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP)''')

        @contextlib.contextmanager
        def isolated_db():
            conn = sqlite3.connect(self.path)
            conn.row_factory = sqlite3.Row
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()
        self.patch = patch('app.main.db', isolated_db)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_records_assistance_request_and_acceptance(self):
        _record_team_escalation('run1', 'task1', 'Web Development', 'model-a', 'model-b', 'provider timeout')
        _record_team_escalation('run1', 'task1', 'Web Development', 'model-a', 'model-b', 'fallback accepted', accepted=True)
        with contextlib.closing(sqlite3.connect(self.path)) as c, c:
            rows = c.execute('SELECT handoff_type,from_agent,to_agent,payload_json FROM team_handoffs ORDER BY rowid').fetchall()
        self.assertEqual([r[0] for r in rows], ['specialist_assistance_requested', 'specialist_assistance_accepted'])
        self.assertEqual(rows[0][1:3], ('model-a', 'model-b'))
        self.assertEqual(json.loads(rows[0][3])['reason'], 'provider timeout')

    def test_reason_is_bounded(self):
        _record_team_escalation('run1', 'task1', 'Research', 'a', 'b', 'x' * 2000)
        with contextlib.closing(sqlite3.connect(self.path)) as c, c:
            payload = json.loads(c.execute('SELECT payload_json FROM team_handoffs').fetchone()[0])
        self.assertEqual(len(payload['reason']), 500)


if __name__ == '__main__':
    unittest.main()

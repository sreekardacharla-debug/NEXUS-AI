import contextlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import HTTPException

from app.main import add_team_shared_context, get_team_activity
from app.models import TeamContextCreate


class TeamHandoffTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'team.sqlite'
        with contextlib.closing(sqlite3.connect(self.path)) as c, c:
            c.row_factory = sqlite3.Row
            c.executescript('''
              CREATE TABLE orchestrator_runs(id TEXT PRIMARY KEY, project TEXT, status TEXT);
              CREATE TABLE orchestrator_tasks(id TEXT PRIMARY KEY, run_id TEXT, task_key TEXT);
              CREATE TABLE team_handoffs(id TEXT PRIMARY KEY, run_id TEXT, from_task TEXT, to_task TEXT,
                from_agent TEXT, to_agent TEXT, handoff_type TEXT, summary TEXT, payload_json TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP);
              CREATE TABLE team_shared_context(id TEXT PRIMARY KEY, run_id TEXT, project TEXT, scope TEXT,
                task_key TEXT, title TEXT, content TEXT, source TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
              INSERT INTO orchestrator_runs VALUES('run1','demo','running');
              INSERT INTO orchestrator_tasks VALUES('row1','run1','task1');
            ''')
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

    def test_adds_team_context_and_activity_is_visible(self):
        result = add_team_shared_context('run1', TeamContextCreate(
            project='demo', title='Architecture decision', content='Use FastAPI and SQLite for this prototype.'))
        self.assertEqual(result['status'], 'shared')
        activity = get_team_activity('run1')
        self.assertEqual(len(activity['shared_context']), 1)
        self.assertEqual(activity['shared_context'][0]['title'], 'Architecture decision')
        self.assertEqual(activity['handoffs'][0]['handoff_type'], 'context_added')

    def test_task_scoped_context_requires_existing_task(self):
        with self.assertRaises(HTTPException) as error:
            add_team_shared_context('run1', TeamContextCreate(
                project='demo', scope='task', task_key='missing', title='Task note', content='Only for one task.'))
        self.assertEqual(error.exception.status_code, 404)

    def test_rejects_project_mismatch_and_settled_runs(self):
        with self.assertRaises(HTTPException) as error:
            add_team_shared_context('run1', TeamContextCreate(
                project='other', title='Note', content='Should not cross projects.'))
        self.assertEqual(error.exception.status_code, 409)
        with contextlib.closing(sqlite3.connect(self.path)) as c, c:
            c.execute("UPDATE orchestrator_runs SET status='completed' WHERE id='run1'")
        with self.assertRaises(HTTPException) as error:
            add_team_shared_context('run1', TeamContextCreate(
                project='demo', title='Late note', content='Run is settled.'))
        self.assertEqual(error.exception.status_code, 409)

    def test_activity_not_found(self):
        with self.assertRaises(HTTPException) as error:
            get_team_activity('unknown')
        self.assertEqual(error.exception.status_code, 404)


if __name__ == '__main__':
    unittest.main()

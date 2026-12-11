import contextlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.main import _sync_specialist_agents


class SpecialistAgentProvisioningTests(unittest.TestCase):
    def _database(self, path):
        with contextlib.closing(sqlite3.connect(path)) as conn, conn:
            conn.execute('''CREATE TABLE specialist_agents (
                id TEXT PRIMARY KEY, category TEXT NOT NULL, agent_name TEXT NOT NULL,
                provider_id INTEGER NOT NULL, provider_name TEXT NOT NULL, model_id TEXT NOT NULL,
                focus TEXT NOT NULL, instructions TEXT NOT NULL, system_prompt TEXT NOT NULL,
                config_json TEXT NOT NULL DEFAULT '{}', score REAL NOT NULL DEFAULT 0,
                evidence_json TEXT NOT NULL DEFAULT '[]', status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(category,provider_id,model_id))''')

    def test_provisions_primary_and_standby_agents_with_safe_tool_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'agents.sqlite'
            self._database(path)

            @contextlib.contextmanager
            def isolated_db():
                conn = sqlite3.connect(path)
                conn.row_factory = sqlite3.Row
                try:
                    yield conn
                    conn.commit()
                finally:
                    conn.close()

            roster = [{"category": "Coding", "specialists": [
                {"provider_id": 1, "provider": "Provider A", "model_id": "coder-a", "score": 91,
                 "tool_calling_status": "verified", "evidence": ["benchmark"]},
                {"provider_id": 2, "provider": "Provider B", "model_id": "coder-b", "score": 80,
                 "tool_calling_status": "unknown", "evidence": ["metadata"]}] }]
            with patch('app.main.db', isolated_db), patch('app.main._specialist_registry_snapshot', return_value=roster):
                result = _sync_specialist_agents()
                with contextlib.closing(sqlite3.connect(path)) as conn, conn:
                    rows = conn.execute('SELECT model_id,status,config_json,system_prompt FROM specialist_agents ORDER BY score DESC').fetchall()
            self.assertEqual(result, {"created": 2, "updated": 0, "active_or_standby": 2})
            self.assertEqual(rows[0][1], 'active')
            self.assertEqual(rows[1][1], 'standby')
            self.assertEqual(__import__('json').loads(rows[0][2])['max_tool_calls'], 2)
            self.assertEqual(__import__('json').loads(rows[1][2])['tool_policy'], 'text-only')
            self.assertNotIn('Defensive', rows[0][3])
            self.assertIn('Software Engineer', rows[0][3])

    def test_sync_is_idempotent_and_marks_removed_models_inactive(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'agents.sqlite'
            self._database(path)

            @contextlib.contextmanager
            def isolated_db():
                conn = sqlite3.connect(path)
                conn.row_factory = sqlite3.Row
                try:
                    yield conn
                    conn.commit()
                finally:
                    conn.close()

            roster = [{"category": "Research", "specialists": [
                {"provider_id": 7, "provider": "Provider", "model_id": "researcher", "score": 72,
                 "tool_calling_status": "unsupported", "evidence": []}]}]
            with patch('app.main.db', isolated_db), patch('app.main._specialist_registry_snapshot', return_value=roster):
                first = _sync_specialist_agents()
                second = _sync_specialist_agents()
                with patch('app.main._specialist_registry_snapshot', return_value=[]):
                    third = _sync_specialist_agents()
                with contextlib.closing(sqlite3.connect(path)) as conn, conn:
                    row = conn.execute('SELECT status FROM specialist_agents').fetchone()
            self.assertEqual(first['created'], 1)
            self.assertEqual(second['created'], 0)
            self.assertEqual(second['updated'], 1)
            self.assertEqual(third['active_or_standby'], 0)
            self.assertEqual(row[0], 'inactive')


if __name__ == '__main__':
    unittest.main()

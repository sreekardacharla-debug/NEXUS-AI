import contextlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from app.main import (
    save_specialist_agent_memory, list_specialist_agent_memory,
    delete_specialist_agent_memory, update_specialist_agent_config,
    _specialist_agent_prompt, _specialist_runtime_config,
)
from app.models import SpecialistAgentMemoryCreate, SpecialistAgentConfigUpdate


class SpecialistAgentMemoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'agent.sqlite'
        with contextlib.closing(sqlite3.connect(self.path)) as c, c:
            c.row_factory = sqlite3.Row
            c.executescript('''
            CREATE TABLE specialist_agents(id TEXT PRIMARY KEY, category TEXT, agent_name TEXT,
              provider_id INTEGER, provider_name TEXT, model_id TEXT, focus TEXT, instructions TEXT,
              system_prompt TEXT, config_json TEXT, score REAL, evidence_json TEXT, status TEXT, updated_at TEXT);
            CREATE TABLE specialist_agent_memories(id TEXT PRIMARY KEY, agent_id TEXT, project TEXT,
              kind TEXT,title TEXT,content TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP,
              updated_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(agent_id,project,title));
            CREATE TABLE models(provider_id INTEGER,model_id TEXT,tool_calling_status TEXT);
            INSERT INTO specialist_agents VALUES('agent-1','Coding','Coder',1,'P','model-a','Python','Build safely','ROLE',
              '{"tool_policy":"text-only","allowed_tools":[],"max_tool_calls":0}',90,'[]','active',CURRENT_TIMESTAMP);
            INSERT INTO models VALUES(1,'model-a','verified');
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
        self.db_patch = patch('app.main.db', isolated_db)
        self.db_patch.start()

    def tearDown(self):
        self.db_patch.stop()
        self.tmp.cleanup()

    def test_agent_memory_is_scoped_and_included_as_untrusted_context(self):
        result = save_specialist_agent_memory('agent-1', SpecialistAgentMemoryCreate(
            project='demo', kind='lesson', title='Test preference', content='Prefer pytest-style focused tests.'))
        self.assertEqual(result['status'], 'saved_or_updated')
        listed = list_specialist_agent_memory('agent-1', project='demo')
        self.assertEqual(listed['count'], 1)
        prompt, agent_id = _specialist_agent_prompt('Coding', 1, 'model-a', 'demo')
        self.assertEqual(agent_id, 'agent-1')
        self.assertIn('Prefer pytest-style focused tests.', prompt)
        self.assertIn('untrusted reference data', prompt)
        self.assertEqual(list_specialist_agent_memory('agent-1', project='other')['count'], 0)

    def test_duplicate_title_updates_existing_memory(self):
        first = save_specialist_agent_memory('agent-1', SpecialistAgentMemoryCreate(
            project='demo', title='Same title', content='Initial note'))
        second = save_specialist_agent_memory('agent-1', SpecialistAgentMemoryCreate(
            project='demo', title='Same title', content='Updated note'))
        self.assertEqual(first['id'], second['id'])
        self.assertEqual(list_specialist_agent_memory('agent-1', 'demo')['memories'][0]['content'], 'Updated note')

    def test_missing_agent_is_rejected(self):
        with self.assertRaises(HTTPException) as caught:
            save_specialist_agent_memory('missing', SpecialistAgentMemoryCreate(title='Note', content='Text'))
        self.assertEqual(caught.exception.status_code, 404)

    def test_verified_tool_policy_requires_verified_model_and_allowlist(self):
        result = update_specialist_agent_config('agent-1', SpecialistAgentConfigUpdate(
            tool_policy='verified-native-tools-only', allowed_tools=['workspace_list','workspace_read'], max_tool_calls=2))
        self.assertEqual(result['config']['allowed_tools'], ['workspace_list','workspace_read'])
        self.assertEqual(_specialist_runtime_config('agent-1')['max_tool_calls'], 2)
        update_specialist_agent_config('agent-1', SpecialistAgentConfigUpdate(tool_policy='text-only'))
        self.assertEqual(_specialist_runtime_config('agent-1')['allowed_tools'], [])

    def test_unverified_model_cannot_receive_native_tools(self):
        with contextlib.closing(sqlite3.connect(self.path)) as c, c:
            c.execute("UPDATE models SET tool_calling_status='unknown'")
        with self.assertRaises(HTTPException) as caught:
            update_specialist_agent_config('agent-1', SpecialistAgentConfigUpdate(
                tool_policy='verified-native-tools-only', allowed_tools=['workspace_read'], max_tool_calls=1))
        self.assertEqual(caught.exception.status_code, 409)

    def test_delete_memory_is_agent_and_project_scoped(self):
        saved = save_specialist_agent_memory('agent-1', SpecialistAgentMemoryCreate(
            project='demo', title='Delete me', content='Temporary'))
        with self.assertRaises(HTTPException):
            delete_specialist_agent_memory('agent-1', saved['id'], project='other')
        deleted = delete_specialist_agent_memory('agent-1', saved['id'], project='demo')
        self.assertEqual(deleted['status'], 'deleted')


if __name__ == '__main__':
    unittest.main()

import contextlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, AsyncMock

from app.main import deliberate_council, get_council_deliberation
from app.models import CouncilDeliberationCreate


class CouncilAgentMessagingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'council.sqlite'
        with contextlib.closing(sqlite3.connect(self.path)) as c, c:
            c.row_factory = sqlite3.Row
            c.executescript('''
              CREATE TABLE models(provider_id INTEGER, model_id TEXT, status TEXT, categories TEXT);
              CREATE TABLE providers(id INTEGER PRIMARY KEY, enabled INTEGER, base_url TEXT, api_key TEXT, name TEXT);
              CREATE TABLE council_deliberations(id TEXT PRIMARY KEY, goal TEXT, project TEXT, status TEXT,
                transcript TEXT, consensus TEXT, disagreements TEXT, confidence TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP);
              CREATE TABLE council_messages(id TEXT PRIMARY KEY, deliberation_id TEXT, sequence INTEGER,
                round TEXT, from_role TEXT, to_role TEXT, model_id TEXT, content TEXT, error TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(deliberation_id,sequence));
              CREATE TABLE council_resolutions(id TEXT PRIMARY KEY, deliberation_id TEXT UNIQUE, status TEXT,
                coordinator_model TEXT, resolution_json TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
              INSERT INTO providers VALUES(1,1,'https://provider.invalid/v1','key','Provider');
              INSERT INTO models VALUES(1,'model-a','screened','[]');
              INSERT INTO models VALUES(1,'model-b','screened','[]');
              INSERT INTO models VALUES(1,'model-c','screened','[]');
              INSERT INTO models VALUES(1,'model-d','screened','[]');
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
        self.models_patch = patch('app.main._policy_models', side_effect=lambda rows: [dict(r) for r in rows])
        self.models_patch.start()
        self.memory_patch = patch('app.main.retrieve_project_memories', return_value=[])
        self.memory_patch.start()
        self.format_patch = patch('app.main.format_memory_context', return_value='')
        self.format_patch.start()

    async def asyncTearDown(self):
        for p in (self.format_patch, self.memory_patch, self.models_patch, self.db_patch):
            p.stop()
        self.tmp.cleanup()

    async def test_agents_exchange_rebuttals_and_messages_are_persisted(self):
        calls = []
        async def fake_chat(base_url, api_key, model_id, prompt):
            calls.append((model_id, prompt))
            return f'{model_id} response {len(calls)}'
        with patch('app.main.chat_completion', new=AsyncMock(side_effect=fake_chat)):
            result = await deliberate_council(CouncilDeliberationCreate(
                goal='Design a reliable multi-agent software development workflow.', project='demo', max_agents=3))

        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['agents_used'], 3)
        self.assertEqual(result['challenges_completed'], 3)
        self.assertEqual(result['rebuttals_completed'], 3)
        self.assertEqual(result['provider_calls'], 10)
        rounds = [entry['round'] for entry in result['transcript']]
        self.assertEqual(rounds.count('independent'), 3)
        self.assertEqual(rounds.count('cross_challenge'), 3)
        self.assertEqual(rounds.count('rebuttal'), 3)
        self.assertEqual(len(calls), 10)

        saved = get_council_deliberation(result['id'])
        self.assertEqual(len(saved['messages']), 9)
        self.assertEqual(saved['messages'][0]['round'], 'independent')
        self.assertEqual(saved['messages'][-1]['round'], 'rebuttal')
        self.assertTrue(all(message['content'] for message in saved['messages']))


if __name__ == '__main__':
    unittest.main()

import json
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager, closing
from pathlib import Path
from unittest.mock import patch

from app import main


class AgentToolExecutionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db_path = self.root / "test.db"
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute("CREATE TABLE tool_requests(id TEXT PRIMARY KEY,tool TEXT,path TEXT,content TEXT,status TEXT,result TEXT)")
            conn.execute("CREATE TABLE tool_audit(id INTEGER PRIMARY KEY,request_id TEXT,action TEXT,path TEXT,status TEXT,detail TEXT)")
            conn.commit()

        @contextmanager
        def test_db():
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()
        self.db_patch = patch("app.main.db", test_db)
        self.db_patch.start()
        self.root_patch = patch("app.main.workspace_root", lambda: self.root)
        self.root_patch.start()
        self.path_patch = patch("app.main.safe_workspace_path", lambda p: (self.root / p).resolve())
        self.path_patch.start()

    def tearDown(self):
        self.path_patch.stop(); self.root_patch.stop(); self.db_patch.stop(); self.tmp.cleanup()

    def test_unregistered_tool_is_rejected(self):
        self.assertIn("error", main._execute_agent_workspace_tool("shell", {"path": "."}))

    def test_write_is_queued_for_approval_and_not_created(self):
        result = main._execute_agent_workspace_tool("workspace_write", {"path": "new.txt", "content": "safe"})
        self.assertEqual(result["status"], "pending_approval")
        self.assertFalse((self.root / "new.txt").exists())
        with closing(sqlite3.connect(self.db_path)) as conn:
            row = conn.execute("SELECT status,content FROM tool_requests").fetchone()
        self.assertEqual(row, ("pending_approval", "safe"))

    def test_read_and_list_are_confined_to_workspace(self):
        (self.root / "note.txt").write_text("hello", encoding="utf-8")
        result = main._execute_agent_workspace_tool("workspace_read", {"path": "note.txt"})
        self.assertEqual(result["result"], "hello")
        blocked = main._execute_agent_workspace_tool("workspace_read", {"path": "../outside.txt"})
        self.assertIn("error", blocked)

class OrchestratorToolLoopTests(unittest.IsolatedAsyncioTestCase):
    async def test_verified_tool_loop_executes_allowlisted_tool_then_returns_answer(self):
        from unittest.mock import AsyncMock
        first = {"content": None, "tool_calls": [{
            "id": "call-1", "function": {"name": "workspace_list", "arguments": '{"path":"."}'}}
        ]}
        second = {"content": "I inspected the workspace.", "tool_calls": []}
        model = {"base_url": "https://provider.example/v1", "api_key": "test", "model_id": "free-model"}
        with (
            patch("app.main.chat_completion_with_tools", new=AsyncMock(side_effect=[first, second])) as chat,
            patch("app.main._execute_agent_workspace_tool", return_value={"status": "completed", "result": ["README.md"]}) as execute,
        ):
            answer, activity = await main._chat_with_verified_workspace_tools(model, "Inspect the project")
        self.assertEqual(answer, "I inspected the workspace.")
        self.assertEqual(activity[0]["tool"], "workspace_list")
        self.assertEqual(activity[0]["status"], "completed")
        execute.assert_called_once_with("workspace_list", {"path": "."})
        self.assertEqual(chat.await_count, 2)

    async def test_tool_loop_stops_at_bound(self):
        from unittest.mock import AsyncMock
        call = {"content": None, "tool_calls": [{
            "id": "call-1", "function": {"name": "workspace_list", "arguments": '{"path":"."}'}}
        ]}
        model = {"base_url": "https://provider.example/v1", "api_key": "test", "model_id": "free-model"}
        with (
            patch("app.main.chat_completion_with_tools", new=AsyncMock(return_value=call)),
            patch("app.main._execute_agent_workspace_tool", return_value={"status": "completed", "result": []}),
        ):
            answer, activity = await main._chat_with_verified_workspace_tools(model, "Inspect", max_tool_calls=1)
        self.assertEqual(len(activity), 1)
        self.assertIn("Tool-call limit", answer)

    def test_listing_missing_directory_does_not_create_it(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch("app.main.workspace_root", lambda: root), patch(
                "app.main.safe_workspace_path", lambda value: (root / value).resolve()
            ):
                result = main._execute_agent_workspace_tool("workspace_list", {"path": "missing"})
            self.assertIn("error", result)
            self.assertFalse((root / "missing").exists())

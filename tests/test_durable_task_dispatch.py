import unittest
from contextlib import contextmanager
from unittest.mock import AsyncMock, patch

from app import main


class _Cursor:
    def __init__(self, row):
        self.row = row
    def fetchone(self):
        return self.row


class _Connection:
    def __init__(self):
        self.rows = iter([
            {"cancel_requested": 0},
            {"status": "queued", "result": None, "error": None},
            {"status": "completed", "result": "verified output", "error": None},
        ])
    def execute(self, *_args, **_kwargs):
        return _Cursor(next(self.rows))


class DurableTaskDispatchTests(unittest.IsolatedAsyncioTestCase):
    async def test_task_job_dispatches_and_marks_job_completed(self):
        connection = _Connection()
        @contextmanager
        def fake_db():
            yield connection

        with patch.object(main, "db", fake_db), \
             patch.object(main, "run_task", new=AsyncMock()) as run_task, \
             patch.object(main, "_job_update") as job_update:
            await main._execute_durable_job({
                "id": "job-1", "job_type": "task", "payload": '{"task_id":"task-1"}',
                "attempts": 1,
            })

        run_task.assert_awaited_once_with("task-1")
        self.assertEqual(job_update.call_args.kwargs["status"], "completed")
        self.assertEqual(job_update.call_args.kwargs["result"], "verified output")

    async def test_completed_task_checkpoint_skips_duplicate_provider_execution(self):
        connection = _Connection()
        connection.rows = iter([
            {"cancel_requested": 0},
            {"status": "completed", "result": "saved result", "error": None},
        ])

        @contextmanager
        def fake_db():
            yield connection

        with patch.object(main, "db", fake_db), \
             patch.object(main, "run_task", new=AsyncMock()) as run_task, \
             patch.object(main, "_job_update") as job_update:
            await main._execute_durable_job({
                "id": "job-restore", "job_type": "task", "payload": '{"task_id":"task-restore"}',
                "attempts": 2,
            })

        run_task.assert_not_awaited()
        self.assertEqual(job_update.call_args.kwargs["status"], "completed")
        self.assertEqual(job_update.call_args.kwargs["result"], "saved result")
        self.assertEqual(job_update.call_args.kwargs["progress_note"], "Recovered completed task checkpoint")


if __name__ == "__main__":
    unittest.main()

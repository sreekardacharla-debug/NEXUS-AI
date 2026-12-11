import contextlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from app import main


class JobLeaseRecoveryTests(unittest.TestCase):
    def _isolated_db(self, path):
        conn = sqlite3.connect(path)
        conn.executescript("""
            CREATE TABLE durable_jobs (
                id TEXT PRIMARY KEY, status TEXT NOT NULL, worker_id TEXT,
                lease_until REAL, attempts INTEGER NOT NULL, max_attempts INTEGER NOT NULL,
                cancel_requested INTEGER NOT NULL DEFAULT 0, progress_note TEXT, error TEXT,
                completed_at TEXT, updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                progress REAL DEFAULT 0, result TEXT, run_after REAL DEFAULT 0
            );
            CREATE TABLE job_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL,
                level TEXT NOT NULL, event TEXT NOT NULL, detail TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
        """)
        conn.commit()
        conn.close()

        @contextlib.contextmanager
        def open_db():
            connection = sqlite3.connect(path)
            connection.row_factory = sqlite3.Row
            try:
                yield connection
                connection.commit()
            finally:
                connection.close()
        return open_db

    def test_expired_leases_retry_only_when_attempts_remain(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "jobs.sqlite"
            open_db = self._isolated_db(path)
            with open_db() as c:
                c.executemany("""INSERT INTO durable_jobs
                    (id,status,worker_id,lease_until,attempts,max_attempts,cancel_requested)
                    VALUES(?, 'running','old-worker',10,?,?,?)""", [
                    ("retry", 1, 3, 0),
                    ("exhausted", 3, 3, 0),
                    ("cancelled", 1, 3, 1),
                    ("still-live", 1, 3, 0),
                ])
                c.execute("UPDATE durable_jobs SET lease_until=500 WHERE id='still-live'")
            with patch.object(main, "db", open_db):
                result = main._recover_expired_jobs(now=100)
            self.assertEqual(result, {"queued": 1, "failed": 1, "cancelled": 1})
            with open_db() as c:
                rows = {r["id"]: dict(r) for r in c.execute("SELECT * FROM durable_jobs")}
                events = c.execute("SELECT COUNT(*) FROM job_events").fetchone()[0]
            self.assertEqual(rows["retry"]["status"], "queued")
            self.assertIsNone(rows["retry"]["worker_id"])
            self.assertIsNone(rows["retry"]["lease_until"])
            self.assertEqual(rows["exhausted"]["status"], "failed")
            self.assertIsNotNone(rows["exhausted"]["completed_at"])
            self.assertEqual(rows["cancelled"]["status"], "cancelled")
            self.assertEqual(rows["still-live"]["status"], "running")
            self.assertEqual(events, 3)

    def test_lease_renewal_requires_current_worker_ownership(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "jobs.sqlite"
            open_db = self._isolated_db(path)
            with open_db() as c:
                c.execute("""INSERT INTO durable_jobs
                    (id,status,worker_id,lease_until,attempts,max_attempts)
                    VALUES('job','running','worker-a',10,1,3)""")
            with patch.object(main, "db", open_db), patch.object(main, "_JOB_LEASE_SECONDS", 900):
                self.assertFalse(main._renew_job_lease_once("job", "worker-b", now=100))
                self.assertTrue(main._renew_job_lease_once("job", "worker-a", now=100))
            with open_db() as c:
                lease = c.execute("SELECT lease_until FROM durable_jobs WHERE id='job'").fetchone()[0]
            self.assertEqual(lease, 1000)

    def test_stale_worker_cannot_update_reclaimed_job(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "jobs.sqlite"
            open_db = self._isolated_db(path)
            with open_db() as c:
                c.execute("""INSERT INTO durable_jobs
                    (id,status,worker_id,lease_until,attempts,max_attempts,progress_note)
                    VALUES('job','running','worker-b',500,2,3,'new owner')""")
            token = main._active_job_worker.set("worker-a")
            try:
                with patch.object(main, "db", open_db):
                    updated = main._job_update("job", progress_note="stale update")
            finally:
                main._active_job_worker.reset(token)
            self.assertFalse(updated)
            with open_db() as c:
                note = c.execute("SELECT progress_note FROM durable_jobs WHERE id='job'").fetchone()[0]
            self.assertEqual(note, "new owner")

    def test_heartbeat_stops_when_worker_no_longer_owns_the_lease(self):
        async def run_test():
            with patch.object(main, "_JOB_HEARTBEAT_SECONDS", 0.01), \
                 patch.object(main, "_renew_job_lease_once", side_effect=[True, False]) as renew, \
                 patch.object(main.asyncio, "sleep", new=AsyncMock()):
                await main._job_lease_heartbeat("job", "worker-a")
            self.assertEqual(renew.call_count, 2)
        import asyncio
        asyncio.run(run_test())


if __name__ == "__main__":
    unittest.main()

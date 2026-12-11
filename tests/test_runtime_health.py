import sqlite3
import unittest
from contextlib import contextmanager
from unittest.mock import patch

from app import main


class RuntimeHealthTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("""CREATE TABLE model_runtime_health (
            provider_id INTEGER NOT NULL, model_id TEXT NOT NULL,
            success_count INTEGER NOT NULL DEFAULT 0, failure_count INTEGER NOT NULL DEFAULT 0,
            consecutive_failures INTEGER NOT NULL DEFAULT 0, avg_latency_ms REAL NOT NULL DEFAULT 0,
            cooldown_until REAL NOT NULL DEFAULT 0, last_error TEXT,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(provider_id,model_id))""")

        @contextmanager
        def fake_db():
            yield self.conn
        self.db_patch = patch.object(main, "db", fake_db)
        self.db_patch.start()

    def tearDown(self):
        self.db_patch.stop()
        self.conn.close()

    def test_failures_create_bounded_cooldown_and_success_clears_it(self):
        main._record_model_outcome(7, "model:free", False, 1000, RuntimeError("secret provider detail"))
        first = self.conn.execute("SELECT * FROM model_runtime_health").fetchone()
        self.assertEqual(first["consecutive_failures"], 1)
        self.assertGreater(first["cooldown_until"], 0)
        self.assertEqual(first["last_error"], "RuntimeError")
        self.assertNotIn("secret provider detail", first["last_error"])

        main._record_model_outcome(7, "model:free", False, 800, TimeoutError("timeout"))
        second = self.conn.execute("SELECT * FROM model_runtime_health").fetchone()
        self.assertEqual(second["consecutive_failures"], 2)
        self.assertEqual(second["failure_count"], 2)

        main._record_model_outcome(7, "model:free", True, 400)
        third = self.conn.execute("SELECT * FROM model_runtime_health").fetchone()
        self.assertEqual(third["consecutive_failures"], 0)
        self.assertEqual(third["success_count"], 1)
        self.assertEqual(third["cooldown_until"], 0)
        self.assertEqual(third["avg_latency_ms"], 2200 / 3)


if __name__ == "__main__":
    unittest.main()

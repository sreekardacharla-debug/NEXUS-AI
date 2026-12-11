import contextlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import main


class IdempotentJobRecoveryTests(unittest.TestCase):
    def test_benchmark_checkpoint_only_includes_successful_cases(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "benchmark.sqlite"
            with contextlib.closing(sqlite3.connect(path)) as conn, conn:
                conn.execute("CREATE TABLE benchmark_results (run_id TEXT, model_id TEXT, case_id TEXT, status TEXT)")
                conn.executemany("INSERT INTO benchmark_results VALUES(?,?,?,?)", [
                    ("run-1", "model-a", "case-1", "completed"),
                    ("run-1", "model-a", "case-2", "failed"),
                    ("run-1", "model-b", "case-1", "completed"),
                    ("run-2", "model-a", "case-3", "completed"),
                ])

            @contextlib.contextmanager
            def open_db():
                conn = sqlite3.connect(path)
                conn.row_factory = sqlite3.Row
                try:
                    yield conn
                    conn.commit()
                finally:
                    conn.close()

            with patch.object(main, "db", open_db):
                restored = main._completed_benchmark_case_keys("run-1")

        self.assertEqual(restored, {("model-a", "case-1"), ("model-b", "case-1")})
        self.assertNotIn(("model-a", "case-2"), restored)


if __name__ == "__main__":
    unittest.main()

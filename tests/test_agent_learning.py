import contextlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.main import (_performance_lookup, _record_agent_performance, _specialist_rank,
                      submit_agent_task_feedback)
from app.models import AgentTaskFeedbackCreate
import app.database as database


@contextlib.contextmanager
def sqlite_connection(path):
    conn = sqlite3.connect(path)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


class AgentLearningTests(unittest.TestCase):
    def test_provider_history_is_preferred_over_legacy_aggregate(self):
        rows = {
            (0, "same-model"): {"provider_id": 0, "quality_total": 15, "quality_count": 5},
            (7, "same-model"): {"provider_id": 7, "quality_total": 20, "quality_count": 5},
        }
        self.assertEqual(_performance_lookup(rows, 7, "same-model")["provider_id"], 7)
        self.assertEqual(_performance_lookup(rows, 8, "same-model")["provider_id"], 0)

    def test_small_samples_are_shrunk_toward_neutral_prior(self):
        model = {"categories": ["Coding"], "score": 50, "status": "screened"}
        one_lucky_run, _ = _specialist_rank(model, "Coding", performance={
            "provider_id": 3, "quality_total": 5, "quality_count": 1,
            "completed_count": 1, "failed_count": 0,
        })
        sustained_quality, evidence = _specialist_rank(model, "Coding", performance={
            "provider_id": 3, "quality_total": 45, "quality_count": 10,
            "completed_count": 10, "failed_count": 0,
        })
        self.assertGreater(sustained_quality, one_lucky_run)
        self.assertIn("learning confidence 67%", evidence)

    def test_repeated_failures_reduce_specialist_score(self):
        model = {"categories": ["Research"], "score": 60, "status": "screened"}
        reliable, _ = _specialist_rank(model, "Research", performance={
            "provider_id": 4, "quality_total": 20, "quality_count": 5,
            "completed_count": 9, "failed_count": 1,
        })
        unreliable, _ = _specialist_rank(model, "Research", performance={
            "provider_id": 4, "quality_total": 10, "quality_count": 5,
            "completed_count": 1, "failed_count": 9,
        })
        self.assertGreater(reliable, unreliable)

    def test_outcomes_are_upserted_by_provider_model_and_category(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "learning.sqlite"
            with sqlite_connection(db_path) as conn:
                conn.execute("""CREATE TABLE agent_performance (
                    provider_id INTEGER NOT NULL, model_id TEXT NOT NULL, category TEXT NOT NULL,
                    completed_count INTEGER NOT NULL DEFAULT 0, failed_count INTEGER NOT NULL DEFAULT 0,
                    quality_total REAL NOT NULL DEFAULT 0, quality_count INTEGER NOT NULL DEFAULT 0,
                    avg_duration_ms INTEGER NOT NULL DEFAULT 0, updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY(provider_id,model_id,category))""")

            @contextlib.contextmanager
            def isolated_db():
                conn = sqlite3.connect(db_path)
                conn.row_factory = sqlite3.Row
                try:
                    yield conn
                    conn.commit()
                finally:
                    conn.close()

            with patch("app.main.db", isolated_db):
                _record_agent_performance(2, "model-x", "Coding", True, 4, 100)
                _record_agent_performance(2, "model-x", "Coding", False, 2, 300)
                _record_agent_performance(3, "model-x", "Coding", True, 5, 50)
            with sqlite_connection(db_path) as conn:
                rows = conn.execute("SELECT provider_id,completed_count,failed_count,quality_total,quality_count,avg_duration_ms FROM agent_performance ORDER BY provider_id").fetchall()
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0], (2, 1, 1, 6.0, 2, 200))
            self.assertEqual(rows[1][0], 3)

    def test_legacy_performance_table_migrates_without_losing_aggregates(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "legacy.sqlite"
            with sqlite_connection(db_path) as conn:
                conn.execute("""CREATE TABLE agent_performance (
                    model_id TEXT NOT NULL, category TEXT NOT NULL, completed_count INTEGER NOT NULL DEFAULT 0,
                    failed_count INTEGER NOT NULL DEFAULT 0, quality_total INTEGER NOT NULL DEFAULT 0,
                    quality_count INTEGER NOT NULL DEFAULT 0, avg_duration_ms INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(model_id,category))""")
                conn.execute("INSERT INTO agent_performance(model_id,category,completed_count,quality_total,quality_count) VALUES('legacy-model','Writing',3,12,4)")

            @contextlib.contextmanager
            def isolated_db():
                conn = sqlite3.connect(db_path)
                conn.row_factory = sqlite3.Row
                try:
                    yield conn
                    conn.commit()
                finally:
                    conn.close()

            with patch("app.database.db", isolated_db):
                database.init_db()
            with sqlite_connection(db_path) as conn:
                columns = {r[1] for r in conn.execute("PRAGMA table_info(agent_performance)")}
                task_columns = {r[1] for r in conn.execute("PRAGMA table_info(orchestrator_tasks)")}
                feedback_table = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='agent_task_feedback'").fetchone()
                row = conn.execute("SELECT provider_id,model_id,category,completed_count,quality_total,quality_count FROM agent_performance").fetchone()
            self.assertIn("provider_id", columns)
            self.assertIn("user_rating_total", columns)
            self.assertIn("assigned_provider_id", task_columns)
            self.assertIsNotNone(feedback_table)
            self.assertEqual(row, (0, "legacy-model", "Writing", 3, 12.0, 4))

    def test_human_feedback_updates_provider_scoped_learning_without_duplicate_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "feedback.sqlite"
            with sqlite_connection(db_path) as conn:
                conn.execute("CREATE TABLE orchestrator_tasks (id TEXT PRIMARY KEY, run_id TEXT, task_key TEXT, status TEXT, assigned_model TEXT, assigned_provider_id INTEGER, category TEXT)")
                conn.execute("CREATE TABLE agent_task_feedback (id TEXT PRIMARY KEY, run_id TEXT, task_id TEXT UNIQUE, provider_id INTEGER, model_id TEXT, category TEXT, rating INTEGER, note TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP)")
                conn.execute("CREATE TABLE agent_performance (provider_id INTEGER, model_id TEXT, category TEXT, completed_count INTEGER DEFAULT 0, failed_count INTEGER DEFAULT 0, quality_total REAL DEFAULT 0, quality_count INTEGER DEFAULT 0, user_rating_total REAL DEFAULT 0, user_rating_count INTEGER DEFAULT 0, avg_duration_ms INTEGER DEFAULT 0, updated_at TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(provider_id,model_id,category))")
                conn.execute("INSERT INTO orchestrator_tasks VALUES('task-row','run-1','t1','completed','model-a',9,'Coding')")

            @contextlib.contextmanager
            def isolated_db():
                conn = sqlite3.connect(db_path)
                conn.row_factory = sqlite3.Row
                try:
                    yield conn
                    conn.commit()
                finally:
                    conn.close()

            with patch("app.main.db", isolated_db):
                first = submit_agent_task_feedback("run-1", "t1", AgentTaskFeedbackCreate(rating=2, note="Needs improvement"))
                second = submit_agent_task_feedback("run-1", "t1", AgentTaskFeedbackCreate(rating=5, note="Much better"))
            with sqlite_connection(db_path) as conn:
                feedback = conn.execute("SELECT provider_id,rating,note FROM agent_task_feedback").fetchone()
                performance = conn.execute("SELECT provider_id,user_rating_total,user_rating_count FROM agent_performance").fetchone()
            self.assertFalse(first["updated"])
            self.assertTrue(second["updated"])
            self.assertEqual(feedback, (9, 5, "Much better"))
            self.assertEqual(performance, (9, 5.0, 1))

    def test_human_ratings_influence_specialist_ranking(self):
        model = {"categories": ["Coding"], "score": 50, "status": "screened"}
        low, _ = _specialist_rank(model, "Coding", performance={
            "provider_id": 2, "completed_count": 3, "failed_count": 1,
            "user_rating_total": 4, "user_rating_count": 2,
        })
        high, evidence = _specialist_rank(model, "Coding", performance={
            "provider_id": 2, "completed_count": 3, "failed_count": 1,
            "user_rating_total": 10, "user_rating_count": 2,
        })
        self.assertGreater(high, low)
        self.assertIn("user feedback", evidence)

    def test_feedback_is_rejected_for_uncompleted_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "pending.sqlite"
            with sqlite_connection(db_path) as conn:
                conn.execute("CREATE TABLE orchestrator_tasks (id TEXT, run_id TEXT, task_key TEXT, status TEXT, assigned_model TEXT, assigned_provider_id INTEGER, category TEXT)")
                conn.execute("INSERT INTO orchestrator_tasks VALUES('row','run-1','t2','running','model-b',1,'Research')")

            @contextlib.contextmanager
            def isolated_db():
                conn = sqlite3.connect(db_path)
                conn.row_factory = sqlite3.Row
                try:
                    yield conn
                    conn.commit()
                finally:
                    conn.close()

            from fastapi import HTTPException
            with patch("app.main.db", isolated_db):
                with self.assertRaises(HTTPException) as error:
                    submit_agent_task_feedback("run-1", "t2", AgentTaskFeedbackCreate(rating=4))
            self.assertEqual(error.exception.status_code, 409)

    def test_v32_schema_migrates_with_human_feedback_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "v32.sqlite"
            with sqlite_connection(db_path) as conn:
                conn.execute("""CREATE TABLE agent_performance (
                    provider_id INTEGER NOT NULL DEFAULT 0, model_id TEXT NOT NULL, category TEXT NOT NULL,
                    completed_count INTEGER NOT NULL DEFAULT 0, failed_count INTEGER NOT NULL DEFAULT 0,
                    quality_total REAL NOT NULL DEFAULT 0, quality_count INTEGER NOT NULL DEFAULT 0,
                    avg_duration_ms INTEGER NOT NULL DEFAULT 0, updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY(provider_id,model_id,category))""")
                conn.execute("INSERT INTO agent_performance(provider_id,model_id,category,completed_count) VALUES(6,'model-v32','Data Science',2)")

            @contextlib.contextmanager
            def isolated_db():
                conn = sqlite3.connect(db_path)
                conn.row_factory = sqlite3.Row
                try:
                    yield conn
                    conn.commit()
                finally:
                    conn.close()

            with patch("app.database.db", isolated_db):
                database.init_db()
            with sqlite_connection(db_path) as conn:
                columns = {r[1] for r in conn.execute("PRAGMA table_info(agent_performance)")}
                row = conn.execute("SELECT provider_id,model_id,category,completed_count,user_rating_count FROM agent_performance").fetchone()
            self.assertIn("user_rating_total", columns)
            self.assertEqual(row, (6, "model-v32", "Data Science", 2, 0))

    def test_feedback_is_rejected_for_legacy_task_without_provider_attribution(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "legacy-task.sqlite"
            with sqlite_connection(db_path) as conn:
                conn.execute("CREATE TABLE orchestrator_tasks (id TEXT, run_id TEXT, task_key TEXT, status TEXT, assigned_model TEXT, assigned_provider_id INTEGER, category TEXT)")
                conn.execute("INSERT INTO orchestrator_tasks VALUES('row','run-1','t3','completed','model-c',NULL,'Writing')")

            @contextlib.contextmanager
            def isolated_db():
                conn = sqlite3.connect(db_path)
                conn.row_factory = sqlite3.Row
                try:
                    yield conn
                    conn.commit()
                finally:
                    conn.close()

            from fastapi import HTTPException
            with patch("app.main.db", isolated_db):
                with self.assertRaises(HTTPException) as error:
                    submit_agent_task_feedback("run-1", "t3", AgentTaskFeedbackCreate(rating=4))
            self.assertEqual(error.exception.status_code, 409)


if __name__ == "__main__":
    unittest.main()

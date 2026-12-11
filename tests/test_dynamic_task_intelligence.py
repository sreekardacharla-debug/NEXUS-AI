import contextlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from app.main import (
    _persist_task_proposals,
    _validate_dynamic_task_proposals,
    approve_dynamic_task_proposal,
    reject_dynamic_task_proposal,
)


class DynamicTaskValidationTests(unittest.TestCase):
    def test_valid_follow_up_is_normalized_and_defaults_to_source_dependency(self):
        result = _validate_dynamic_task_proposals([
            {"title": "  Add integration tests ", "objective": "Cover the API boundary.",
             "category": "Coding", "rationale": "No test coverage was included."}
        ], "build", {"build", "research"}, ["Research"])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["title"], "Add integration tests")
        self.assertEqual(result[0]["depends_on"], ["build"])

    def test_unknown_dependencies_duplicate_titles_and_bad_categories_are_rejected(self):
        result = _validate_dynamic_task_proposals([
            {"title": "Unknown dependency", "objective": "A" * 30, "category": "Coding",
             "depends_on": ["missing"]},
            {"title": "Existing title", "objective": "A" * 30, "category": "Coding"},
            {"title": "Bad category", "objective": "A" * 30, "category": "Anything"},
        ], "build", {"build"}, ["Existing title"])
        self.assertEqual(result, [])

    def test_only_two_suggestions_are_accepted_and_fields_are_bounded(self):
        items = [{"title": f"Task {i}", "objective": "Objective " + ("x" * 1850),
                  "category": "Research"} for i in range(4)]
        result = _validate_dynamic_task_proposals(items, "source", {"source"})
        self.assertEqual(result, [])  # oversized objectives are dropped
        items = [{"title": f"Task {i}", "objective": "A bounded objective", "category": "Research"}
                 for i in range(4)]
        self.assertEqual(len(_validate_dynamic_task_proposals(items, "source", {"source"})), 2)


class DynamicTaskPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "nexus.sqlite"
        with contextlib.closing(sqlite3.connect(self.path)) as c, c:
            c.executescript("""
                CREATE TABLE orchestrator_tasks (id TEXT, run_id TEXT, task_key TEXT, title TEXT);
                CREATE TABLE orchestrator_task_proposals (
                    id TEXT PRIMARY KEY, run_id TEXT, source_task TEXT, title TEXT, objective TEXT,
                    category TEXT, depends_on_json TEXT, rationale TEXT, proposed_by TEXT,
                    status TEXT DEFAULT 'pending', created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    reviewed_at TEXT, UNIQUE(run_id,title COLLATE NOCASE));
                CREATE TABLE team_handoffs (
                    id TEXT PRIMARY KEY, run_id TEXT, from_task TEXT, to_task TEXT, from_agent TEXT,
                    to_agent TEXT, handoff_type TEXT, summary TEXT, payload_json TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP);
            """)
            c.execute("INSERT INTO orchestrator_tasks VALUES('row1','run1','build','Build feature')")

        @contextlib.contextmanager
        def isolated_db():
            conn = sqlite3.connect(self.path)
            conn.row_factory = sqlite3.Row
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()
        self.patch = patch("app.main.db", isolated_db)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_suggestions_are_saved_pending_not_automatically_executed(self):
        saved = _persist_task_proposals("run1", "build", "reviewer-x", [
            {"title": "Add API tests", "objective": "Test the API contract thoroughly.", "category": "Coding"}
        ])
        self.assertEqual(len(saved), 1)
        with contextlib.closing(sqlite3.connect(self.path)) as c, c:
            proposal = c.execute("SELECT status,depends_on_json FROM orchestrator_task_proposals").fetchone()
            handoff = c.execute("SELECT handoff_type FROM team_handoffs").fetchone()
        self.assertEqual(proposal[0], "pending")
        self.assertEqual(json.loads(proposal[1]), ["build"])
        self.assertEqual(handoff[0], "dynamic_task_proposed")


class DynamicTaskApprovalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "nexus.sqlite"
        plan = {"tasks": [
            {"id": "research", "title": "Research", "objective": "Collect evidence", "category": "Research", "depends_on": []},
            {"id": "build", "title": "Build", "objective": "Build feature", "category": "Coding", "depends_on": ["research"]},
        ], "acceptance_criteria": ["Feature works"], "max_concurrency": 2, "dynamic_task_limit": 2}
        with contextlib.closing(sqlite3.connect(self.path)) as c, c:
            c.executescript("""
                CREATE TABLE orchestrator_runs (id TEXT PRIMARY KEY, goal TEXT, project TEXT, status TEXT, plan TEXT, error TEXT, updated_at TEXT);
                CREATE TABLE orchestrator_tasks (id TEXT PRIMARY KEY, run_id TEXT, task_key TEXT, status TEXT, UNIQUE(run_id,task_key));
                CREATE TABLE orchestrator_task_proposals (id TEXT PRIMARY KEY, run_id TEXT, source_task TEXT, title TEXT, objective TEXT, category TEXT, depends_on_json TEXT, rationale TEXT, proposed_by TEXT, status TEXT, reviewed_at TEXT);
                CREATE TABLE team_handoffs (id TEXT PRIMARY KEY, run_id TEXT, from_task TEXT, to_task TEXT, from_agent TEXT, to_agent TEXT, handoff_type TEXT, summary TEXT, payload_json TEXT);
                CREATE TABLE durable_jobs (id TEXT PRIMARY KEY, job_type TEXT, payload TEXT, status TEXT, max_attempts INTEGER, progress REAL, progress_note TEXT);
                CREATE TABLE job_events (id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT, level TEXT, event TEXT, detail TEXT);
            """)
            c.execute("INSERT INTO orchestrator_runs VALUES(?,?,?,?,?,?,CURRENT_TIMESTAMP)",
                      ("run1", "Build and verify feature", "default", "completed", json.dumps(plan), None))
            c.executemany("INSERT INTO orchestrator_tasks VALUES(?,?,?,?)", [
                ("r1", "run1", "research", "completed"), ("r2", "run1", "build", "completed")])
            c.execute("INSERT INTO orchestrator_task_proposals VALUES(?,?,?,?,?,?,?,?,?,'pending',NULL)",
                      ("proposal1", "run1", "build", "Add integration tests", "Test all API boundaries.",
                       "Coding", json.dumps(["build"]), "Review found no integration tests.", "reviewer-x"))

        @contextlib.contextmanager
        def isolated_db():
            conn = sqlite3.connect(self.path)
            conn.row_factory = sqlite3.Row
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()
        self.patch = patch("app.main.db", isolated_db)
        self.patch.start()
        self.team_patch = patch("app.main._form_specialist_team", return_value={
            "task_assignments": [], "unique_specialist_models": 0, "unassigned_tasks": []})
        self.team_patch.start()

    def tearDown(self):
        self.team_patch.stop()
        self.patch.stop()
        self.tmp.cleanup()

    def test_approval_queues_continuation_and_keeps_original_checkpoints(self):
        result = approve_dynamic_task_proposal("run1", "proposal1")
        self.assertEqual(result["status"], "queued")
        with contextlib.closing(sqlite3.connect(self.path)) as c, c:
            statuses = c.execute("SELECT task_key,status FROM orchestrator_tasks ORDER BY task_key").fetchall()
            job = c.execute("SELECT payload FROM durable_jobs WHERE id=?", (result["job_id"],)).fetchone()
            proposal_status = c.execute("SELECT status FROM orchestrator_task_proposals WHERE id='proposal1'").fetchone()[0]
        self.assertEqual(statuses, [("build", "completed"), ("research", "completed")])
        self.assertEqual(len(json.loads(job[0])["plan"]), 3)
        self.assertEqual(proposal_status, "approved")

    def test_rejection_is_persisted(self):
        result = reject_dynamic_task_proposal("run1", "proposal1")
        self.assertEqual(result["status"], "rejected")
        with contextlib.closing(sqlite3.connect(self.path)) as c, c:
            status = c.execute("SELECT status FROM orchestrator_task_proposals WHERE id='proposal1'").fetchone()[0]
        self.assertEqual(status, "rejected")

    def test_approval_is_blocked_when_a_prerequisite_is_unfinished(self):
        with contextlib.closing(sqlite3.connect(self.path)) as c, c:
            c.execute("UPDATE orchestrator_tasks SET status='failed' WHERE task_key='build'")
        with self.assertRaises(HTTPException) as ctx:
            approve_dynamic_task_proposal("run1", "proposal1")
        self.assertEqual(ctx.exception.status_code, 409)


if __name__ == "__main__":
    unittest.main()

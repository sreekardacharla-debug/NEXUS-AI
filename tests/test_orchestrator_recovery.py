import unittest
from app.main import _restore_orchestrator_checkpoint, validate_orchestration_plan


class OrchestratorRecoveryTests(unittest.TestCase):
    def test_completed_tasks_are_restored_and_unfinished_tasks_are_rescheduled(self):
        rows = [
            {"task_key": "research", "status": "completed", "output": "saved evidence"},
            {"task_key": "build", "status": "running", "output": None},
            {"task_key": "review", "status": "failed", "output": None},
        ]
        done, pending = _restore_orchestrator_checkpoint(rows, {"research", "build", "review"})
        self.assertEqual(done["research"]["output"], "saved evidence")
        self.assertEqual(pending, {"build", "review"})

    def test_unknown_checkpoint_rows_are_ignored(self):
        rows = [{"task_key": "stale", "status": "completed", "output": "old"}]
        done, pending = _restore_orchestrator_checkpoint(rows, {"current"})
        self.assertEqual(done, {})
        self.assertEqual(pending, {"current"})

    def test_dependency_plan_remains_valid_for_resume(self):
        plan = validate_orchestration_plan({"tasks": [
            {"id": "a", "title": "Research", "objective": "Collect facts", "depends_on": []},
            {"id": "b", "title": "Synthesize", "objective": "Combine findings", "depends_on": ["a"]},
        ]}, 3)
        self.assertEqual(plan[1]["depends_on"], ["a"])


if __name__ == "__main__":
    unittest.main()

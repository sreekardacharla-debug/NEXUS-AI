import unittest
from unittest.mock import patch
from app.main import _form_specialist_team


class SpecialistTeamFormationTests(unittest.TestCase):
    def test_assigns_category_lead_and_standby(self):
        def candidates(category):
            return [
                {"provider_id": 1, "model_id": f"{category}-best", "provider_name": "Free A",
                 "specialist_score": 90, "verified_free": True, "tool_calling_status": "verified"},
                {"provider_id": 2, "model_id": f"{category}-backup", "provider_name": "Free B",
                 "specialist_score": 80, "verified_free": True, "tool_calling_status": "unknown"},
            ]
        plan = [
            {"id": "t1", "title": "Build UI", "category": "Web Development"},
            {"id": "t2", "title": "Review security", "category": "Cybersecurity"},
        ]
        with patch("app.main._orchestrator_candidates", side_effect=candidates), \
             patch("app.main._model_quality_bonus", return_value=0):
            team = _form_specialist_team(plan)
        self.assertEqual(len(team["task_assignments"]), 2)
        self.assertEqual(team["task_assignments"][0]["lead"]["model_id"], "Web Development-best")
        self.assertEqual(team["task_assignments"][0]["standby"][0]["model_id"], "Web Development-backup")
        self.assertEqual(team["task_assignments"][1]["lead"]["model_id"], "Cybersecurity-best")
        self.assertEqual(team["unique_specialist_models"], 4)
        self.assertTrue(team["coordinator"]["verified_free"])

    def test_marks_missing_specialty_without_fabricating_assignment(self):
        with patch("app.main._orchestrator_candidates", return_value=[]), \
             patch("app.main._model_quality_bonus", return_value=0):
            team = _form_specialist_team([{"id": "t1", "title": "Research", "category": "Research"}])
        self.assertIsNone(team["task_assignments"][0]["lead"])
        self.assertEqual(team["unassigned_tasks"], ["t1"])
        self.assertIsNone(team["coordinator"])

    def test_team_is_bounded_to_two_models_per_task(self):
        pool = [{"provider_id": i, "model_id": f"m{i}", "provider_name": "p",
                 "specialist_score": 100-i, "verified_free": True} for i in range(1, 8)]
        with patch("app.main._orchestrator_candidates", return_value=pool), \
             patch("app.main._model_quality_bonus", return_value=0):
            team = _form_specialist_team([{"id": "t1", "title": "Code", "category": "Coding"}])
        self.assertEqual(len(team["task_assignments"][0]["standby"]), 1)
        self.assertEqual(team["unique_specialist_models"], 2)


if __name__ == "__main__":
    unittest.main()

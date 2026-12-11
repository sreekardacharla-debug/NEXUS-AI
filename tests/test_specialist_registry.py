import unittest
from app.main import _specialist_rank


class SpecialistRegistryTests(unittest.TestCase):
    def test_explicit_category_capability_beats_generalist_at_equal_base_score(self):
        specialist = {"categories": ["Coding"], "score": 70, "status": "screened"}
        generalist = {"categories": ["Reasoning"], "score": 70, "status": "screened"}
        specialist_score, evidence = _specialist_rank(specialist, "Coding")
        generalist_score, _ = _specialist_rank(generalist, "Coding")
        self.assertGreater(specialist_score, generalist_score)
        self.assertIn("category metadata", evidence)

    def test_reviewed_performance_contributes_to_specialist_ranking(self):
        model = {"categories": ["Research"], "score": 50, "status": "screened"}
        history = {"quality_total": 20, "quality_count": 5, "completed_count": 8, "failed_count": 2}
        score, evidence = _specialist_rank(model, "Research", performance=history)
        self.assertGreater(score, 50)
        self.assertIn("reviewed task history", evidence)

    def test_unreviewed_model_does_not_receive_performance_bonus(self):
        model = {"categories": ["Writing"], "score": 50, "status": "discovered"}
        score, evidence = _specialist_rank(model, "Writing", performance={"quality_count": 0})
        self.assertEqual(score, 58)
        self.assertNotIn("reviewed task history", evidence)

    def test_invalid_category_metadata_is_handled_as_generalist(self):
        model = {"categories": "not-json", "score": 10, "status": "discovered"}
        score, evidence = _specialist_rank(model, "Cybersecurity")
        self.assertEqual(score, 10)
        self.assertIn("generalist fallback", evidence)


if __name__ == "__main__":
    unittest.main()

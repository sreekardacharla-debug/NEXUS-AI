import unittest
from app.intelligence import capability_profile


class CapabilityProfileTests(unittest.TestCase):
    def test_benchmark_evidence_ranks_above_metadata_estimate(self):
        profile = capability_profile("model-x", ["Writing", "Reasoning"],
            benchmark_scores={"Coding": 82}, benchmark_samples={"Coding": 3})
        self.assertEqual(profile["best_fit"], "Coding")
        self.assertTrue(profile["benchmark_verified"])
        self.assertEqual(profile["profile_status"], "benchmark-screened")

    def test_metadata_is_explicitly_low_confidence_and_not_verified(self):
        profile = capability_profile("coder-model", ["Coding"])
        self.assertEqual(profile["specialties"][0]["evidence"], "model-metadata-estimate")
        self.assertFalse(profile["benchmark_verified"])
        self.assertEqual(profile["specialties"][0]["confidence"], 0.1)

    def test_heuristic_screen_is_distinguished_from_benchmark(self):
        profile = capability_profile("model-x", [], heuristic_scores={"Research": 76})
        self.assertEqual(profile["profile_status"], "screened")
        self.assertEqual(profile["specialties"][0]["evidence"], "heuristic-screen")
        self.assertFalse(profile["benchmark_verified"])

    def test_profile_clamps_scores_and_ignores_unknown_categories(self):
        profile = capability_profile("model-x", [], heuristic_scores={"Coding": 120, "Mystery": 99})
        self.assertEqual(len(profile["specialties"]), 1)
        self.assertEqual(profile["specialties"][0]["score"], 100)


if __name__ == "__main__":
    unittest.main()

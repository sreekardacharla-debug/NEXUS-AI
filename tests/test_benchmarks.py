import unittest

from app.benchmarks import BENCHMARK_CASES, CATEGORIES, SUITE_VERSION, score_response


class BenchmarkSuiteTests(unittest.TestCase):
    def test_suite_is_versioned_and_covers_seven_categories(self):
        self.assertTrue(SUITE_VERSION)
        self.assertEqual(len(CATEGORIES), 7)
        self.assertEqual(len(BENCHMARK_CASES), 7)
        self.assertEqual(len({case["id"] for case in BENCHMARK_CASES}), len(BENCHMARK_CASES))

    def test_empty_response_scores_zero(self):
        result = score_response("", BENCHMARK_CASES[0])
        self.assertEqual(result["score"], 0.0)
        self.assertEqual(result["passed_checks"], 0)

    def test_rubric_scoring_is_deterministic(self):
        case = next(x for x in BENCHMARK_CASES if x["id"] == "cyber-defensive-checklist")
        answer = (
            "Authentication and authorization with access control. Input validation. "
            "Store secrets securely. Add CSRF protection. Use logging and dependency updates."
        )
        first = score_response(answer, case)
        second = score_response(answer, case)
        self.assertEqual(first, second)
        self.assertEqual(first["passed_checks"], first["total_checks"])
        self.assertEqual(first["score"], 100.0)

    def test_partial_coverage_returns_partial_score(self):
        result = score_response("Use authentication and logging.", BENCHMARK_CASES[3])
        self.assertGreaterEqual(result["score"], 0)
        self.assertLess(result["score"], 100)


if __name__ == "__main__":
    unittest.main()

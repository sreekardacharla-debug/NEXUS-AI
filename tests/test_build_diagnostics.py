import unittest
from app.main import _classify_test_result

class BuildDiagnosticsTests(unittest.TestCase):
    def test_assertion_failure_is_classified(self):
        result = _classify_test_result({"status": "failed", "output": "FAIL: test_value\nAssertionError: 1 != 2"})
        self.assertIn("assertion_failure", [x["code"] for x in result["diagnostics"]])
        self.assertIn("repair proposal", result["repair_guidance"])
    def test_import_error_is_classified(self):
        result = _classify_test_result({"status": "failed", "output": "ModuleNotFoundError: No module named 'xyz'"})
        self.assertEqual(result["diagnostics"][0]["code"], "import_error")
    def test_timeout_is_classified(self):
        result = _classify_test_result({"status": "timed_out", "output": ""})
        self.assertEqual(result["diagnostics"][0]["code"], "timeout")
    def test_pass_has_no_diagnostics(self):
        result = _classify_test_result({"status": "passed", "output": "Ran 2 tests\\nOK"})
        self.assertEqual(result["diagnostics"], [])
        self.assertEqual(result["failure_summary"], "No detected test failures.")

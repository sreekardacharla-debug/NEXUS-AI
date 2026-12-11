import unittest
from app.main import _safe_error_text


class ErrorRedactionTests(unittest.TestCase):
    def test_redacts_bearer_and_common_provider_tokens(self):
        value = _safe_error_text(
            "401 Bearer abc.def_123 and sk-12345678901234567890 plus ghp_12345678901234567890"
        )
        self.assertNotIn("abc.def_123", value)
        self.assertNotIn("sk-12345678901234567890", value)
        self.assertNotIn("ghp_12345678901234567890", value)
        self.assertGreaterEqual(value.count("[REDACTED]"), 3)

    def test_redacts_key_value_and_url_query_credentials(self):
        value = _safe_error_text("api_key=secret123 https://x.test/?access_token=private")
        self.assertNotIn("secret123", value)
        self.assertNotIn("private", value)

    def test_bounds_and_flattens_diagnostic_text(self):
        value = _safe_error_text("line1\nline2\tline3", 8)
        self.assertLessEqual(len(value), 8)
        self.assertNotIn("\n", value)
        self.assertNotIn("\t", value)


if __name__ == "__main__":
    unittest.main()

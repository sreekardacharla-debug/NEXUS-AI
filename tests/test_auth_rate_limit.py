import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from app import auth


class AuthRateLimitTests(unittest.TestCase):
    def test_failed_attempts_trigger_persistent_temporary_block(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(auth, "AUTH_DB", Path(tmp) / "auth.sqlite"):
            auth.init_auth_db()
            identity = "127.0.0.1|person@example.com"
            for i in range(10):
                auth.record_login_attempt(identity, False, now=1000 + i)
            retry = auth.check_login_rate_limit(identity, now=1010)
            self.assertEqual(retry, 899)
            self.assertGreater(auth.check_login_rate_limit(identity, now=1010), 0)

    def test_success_clears_rate_limit_bucket(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(auth, "AUTH_DB", Path(tmp) / "auth.sqlite"):
            auth.init_auth_db()
            identity = "127.0.0.1|person@example.com"
            for i in range(10):
                auth.record_login_attempt(identity, False, now=1000 + i)
            auth.record_login_attempt(identity, True, now=1010)
            self.assertEqual(auth.check_login_rate_limit(identity, now=1010), 0)

    def test_rate_limit_isolated_by_identity(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(auth, "AUTH_DB", Path(tmp) / "auth.sqlite"):
            auth.init_auth_db()
            for i in range(10):
                auth.record_login_attempt("127.0.0.1|a@example.com", False, now=1000 + i)
            self.assertEqual(auth.check_login_rate_limit("127.0.0.1|b@example.com", now=1010), 0)

    def test_concurrent_failures_are_counted_atomically(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(auth, "AUTH_DB", Path(tmp) / "auth.sqlite"):
            auth.init_auth_db()
            identity = "127.0.0.1|parallel@example.com"
            attempts = 24
            with ThreadPoolExecutor(max_workers=attempts) as pool:
                futures = [pool.submit(auth.record_login_attempt, identity, False, 1000,
                                       limit=attempts, window_seconds=900, block_seconds=120)
                           for _ in range(attempts)]
                for future in futures:
                    future.result()
            bucket = auth.hashlib.sha256(identity.encode("utf-8", "replace")).hexdigest()
            with auth._auth_conn() as c:
                row = c.execute("SELECT attempt_count,blocked_until FROM auth_rate_limits WHERE bucket=?",
                                (bucket,)).fetchone()
            self.assertEqual(int(row["attempt_count"]), attempts)
            self.assertEqual(int(row["blocked_until"]), 1120)

    def test_window_expiry_resets_failed_attempts(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(auth, "AUTH_DB", Path(tmp) / "auth.sqlite"):
            auth.init_auth_db()
            identity = "127.0.0.1|person@example.com"
            for i in range(10):
                auth.record_login_attempt(identity, False, now=1000 + i)
            self.assertEqual(auth.check_login_rate_limit(identity, now=2000), 0)


if __name__ == "__main__":
    unittest.main()

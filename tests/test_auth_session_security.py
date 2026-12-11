import tempfile
import unittest
import time
from pathlib import Path
from unittest.mock import patch

from app import auth


class AuthSessionSecurityTests(unittest.TestCase):
    def test_revoke_all_sessions_invalidates_every_token_for_user(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(auth, "AUTH_DB", Path(tmp) / "auth.sqlite"):
            auth.init_auth_db()
            with auth._auth_conn() as c:
                c.execute("INSERT INTO users(id,email,password_hash,created_at) VALUES(?,?,?,?)",
                          ("u1", "u@example.com", "unused", 1))
                c.executemany("INSERT INTO sessions(token_hash,user_id,expires_at,created_at) VALUES(?,?,?,?)", [
                    (auth._token_hash("token-a"), "u1", 9999999999, 1),
                    (auth._token_hash("token-b"), "u1", 9999999999, 2),
                ])
            self.assertEqual(auth.revoke_all_sessions("u1"), 2)
            self.assertIsNone(auth.resolve_session("token-a"))
            self.assertIsNone(auth.resolve_session("token-b"))

    def test_prune_expired_sessions_keeps_active_sessions(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(auth, "AUTH_DB", Path(tmp) / "auth.sqlite"):
            auth.init_auth_db()
            now = int(time.time())
            with auth._auth_conn() as c:
                c.execute("INSERT INTO users(id,email,password_hash,created_at) VALUES(?,?,?,?)",
                          ("u1", "u@example.com", "unused", 1))
                c.executemany("INSERT INTO sessions(token_hash,user_id,expires_at,created_at) VALUES(?,?,?,?)", [
                    (auth._token_hash("expired"), "u1", now - 1, 1),
                    (auth._token_hash("active"), "u1", now + 3600, 2),
                ])
            self.assertEqual(auth.prune_expired_sessions(now=now), 1)
            self.assertIsNone(auth.resolve_session("expired"))
            self.assertIsNotNone(auth.resolve_session("active"))


if __name__ == "__main__":
    unittest.main()

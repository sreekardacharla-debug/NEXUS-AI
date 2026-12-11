import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import auth


class AuthSessionManagementTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "auth.sqlite"
        self.patch = patch.object(auth, "AUTH_DB", self.db_path)
        self.patch.start()
        auth.init_auth_db()
        with auth._auth_conn() as c:
            c.execute("INSERT INTO users(id,email,password_hash,created_at) VALUES(?,?,?,?)",
                      ("user-1", "user@example.com", "x", 1))
            c.execute("INSERT INTO users(id,email,password_hash,created_at) VALUES(?,?,?,?)",
                      ("user-2", "other@example.com", "x", 2))
            c.execute("INSERT INTO sessions(token_hash,user_id,expires_at,created_at) VALUES(?,?,?,?)",
                      (auth._token_hash("current-token"), "user-1", 9999999999, 100))
            c.execute("INSERT INTO sessions(token_hash,user_id,expires_at,created_at) VALUES(?,?,?,?)",
                      (auth._token_hash("other-token"), "user-1", 9999999999, 200))
            c.execute("INSERT INTO sessions(token_hash,user_id,expires_at,created_at) VALUES(?,?,?,?)",
                      (auth._token_hash("different-user-token"), "user-2", 9999999999, 300))

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_auth_connection_is_closed_after_context(self):
        with auth._auth_conn() as connection:
            connection.execute("SELECT 1").fetchone()
        with self.assertRaises(Exception):
            connection.execute("SELECT 1")

    def test_list_sessions_marks_current_without_exposing_tokens(self):
        rows = auth.list_user_sessions("user-1", "current-token")
        self.assertEqual(len(rows), 2)
        self.assertEqual(sum(1 for row in rows if row["current"]), 1)
        self.assertNotIn("token_hash", rows[0])
        self.assertNotIn("current-token", repr(rows))

    def test_revoke_others_preserves_current_and_other_accounts(self):
        count = auth.revoke_other_sessions("user-1", "current-token")
        self.assertEqual(count, 1)
        rows = auth.list_user_sessions("user-1", "current-token")
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["current"])
        self.assertEqual(len(auth.list_user_sessions("user-2")), 1)

    def test_revoke_all_when_no_current_token(self):
        count = auth.revoke_other_sessions("user-1", None)
        self.assertEqual(count, 2)
        self.assertEqual(auth.list_user_sessions("user-1"), [])


if __name__ == "__main__":
    unittest.main()

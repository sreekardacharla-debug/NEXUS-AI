import contextlib
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from cryptography.fernet import Fernet

from app.main import get_system_readiness


class ReleaseReadinessTests(unittest.TestCase):
    def _isolated_database(self, path):
        with contextlib.closing(sqlite3.connect(path)) as conn, conn:
            conn.execute("CREATE TABLE providers (id INTEGER PRIMARY KEY, enabled INTEGER NOT NULL)")
            conn.execute("CREATE TABLE models (id INTEGER PRIMARY KEY, verified_free INTEGER NOT NULL DEFAULT 0)")
            conn.execute("INSERT INTO providers(id,enabled) VALUES(1,1)")
            conn.execute("INSERT INTO models(id,verified_free) VALUES(1,1)")

        @contextlib.contextmanager
        def open_db():
            conn = sqlite3.connect(path)
            conn.row_factory = sqlite3.Row
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()
        return open_db

    def test_missing_persistent_encryption_key_blocks_deployment_readiness(self):
        with tempfile.TemporaryDirectory() as tmp:
            open_db = self._isolated_database(Path(tmp) / "readiness.sqlite")
            with patch("app.main.db", open_db), patch("app.main.auth_database_status", return_value={"backend": "sqlite", "reachable": True}), patch.dict(os.environ, {
                "NEXUS_COOKIE_SECURE": "false",
                "NEXUS_ALLOW_REGISTRATION": "true",
                "NEXUS_ALLOW_PAID_MODELS": "true",
            }, clear=True):
                result = get_system_readiness()
        self.assertEqual(result["status"], "blocked")
        self.assertGreater(result["summary"]["blockers"], 0)
        self.assertFalse(result["provider_calls_made"])
        self.assertTrue(any(x["id"] == "paid_model_policy" and x["status"] == "warning" for x in result["checks"]))

    def test_valid_configuration_can_pass_preflight_without_network_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            open_db = self._isolated_database(Path(tmp) / "readiness.sqlite")
            env = {
                "NEXUS_ENCRYPTION_KEY": Fernet.generate_key().decode(),
                "NEXUS_COOKIE_SECURE": "true",
                "NEXUS_ALLOW_REGISTRATION": "false",
                "NEXUS_ALLOW_PAID_MODELS": "false",
                "NEXUS_SEARXNG_URL": "https://search.example.com",
                "NEXUS_SEARXNG_TOKEN": "test-token-not-returned",
            }
            with patch("app.main.db", open_db), patch.dict(os.environ, env, clear=True):
                result = get_system_readiness()
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["summary"]["enabled_providers"], 1)
        self.assertEqual(result["summary"]["models_marked_free"], 1)
        self.assertNotIn("test-token-not-returned", repr(result))

    def test_postgres_auth_backend_is_reported_without_exposing_connection_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            open_db = self._isolated_database(Path(tmp) / "readiness.sqlite")
            secret_url = "postgresql://nexus_user:do-not-leak@example.test/nexus_auth"
            env = {
                "NEXUS_ENCRYPTION_KEY": Fernet.generate_key().decode(),
                "NEXUS_COOKIE_SECURE": "true",
                "NEXUS_ALLOW_REGISTRATION": "false",
                "NEXUS_ALLOW_PAID_MODELS": "false",
                "NEXUS_AUTH_DATABASE_URL": secret_url,
                "NEXUS_DATA_DIR": str(Path(tmp) / "data"),
                "NEXUS_AUTH_DB": str(Path(tmp) / "data" / "auth.sqlite"),
                "NEXUS_DB_PATH": str(Path(tmp) / "data" / "app.sqlite"),
            }
            with patch("app.main.db", open_db), \
                 patch("app.main.auth_database_status", return_value={"backend": "postgresql", "reachable": True}), \
                 patch.dict(os.environ, env, clear=True):
                result = get_system_readiness()
        auth_check = next(item for item in result["checks"] if item["id"] == "auth_database")
        self.assertEqual(auth_check["status"], "ok")
        self.assertIn("postgresql", auth_check["detail"])
        self.assertNotIn("do-not-leak", repr(result))
        self.assertFalse(result["provider_calls_made"])

    def test_remote_plain_http_search_endpoint_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            open_db = self._isolated_database(Path(tmp) / "readiness.sqlite")
            env = {
                "NEXUS_ENCRYPTION_KEY": Fernet.generate_key().decode(),
                "NEXUS_COOKIE_SECURE": "true",
                "NEXUS_ALLOW_REGISTRATION": "false",
                "NEXUS_ALLOW_PAID_MODELS": "false",
                "NEXUS_SEARXNG_URL": "http://search.example.com",
                "NEXUS_SEARXNG_TOKEN": "test-token",
            }
            with patch("app.main.db", open_db), patch.dict(os.environ, env, clear=True):
                result = get_system_readiness()
        searx = next(x for x in result["checks"] if x["id"] == "searxng")
        self.assertEqual(searx["status"], "blocked")
        self.assertEqual(result["status"], "blocked")


if __name__ == "__main__":
    unittest.main()

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from cryptography.fernet import Fernet

from app.config import validate_runtime_config


class DeploymentRuntimeTests(unittest.TestCase):
    def test_production_requires_persistent_encryption_key(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "NEXUS_ENV": "production", "NEXUS_ENCRYPTION_KEY": "",
            "NEXUS_DATA_DIR": tmp, "NEXUS_AUTH_DB": str(Path(tmp) / "auth.db"),
            "NEXUS_DB_PATH": str(Path(tmp) / "app.db"),
        }, clear=False):
            with self.assertRaisesRegex(RuntimeError, "required in production"):
                validate_runtime_config()

    def test_production_accepts_valid_key_and_writable_paths(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "NEXUS_ENV": "production", "NEXUS_ENCRYPTION_KEY": Fernet.generate_key().decode(),
            "NEXUS_DATA_DIR": tmp, "NEXUS_AUTH_DB": str(Path(tmp) / "auth.db"),
            "NEXUS_DB_PATH": str(Path(tmp) / "app.db"),
        }, clear=False):
            result = validate_runtime_config()
            self.assertTrue(Path(tmp).exists())
        self.assertEqual(result["environment"], "production")
        self.assertTrue(result["persistent_key_configured"])

    def test_invalid_production_key_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "NEXUS_ENV": "prod", "NEXUS_ENCRYPTION_KEY": "not-a-fernet-key",
            "NEXUS_DATA_DIR": tmp, "NEXUS_AUTH_DB": str(Path(tmp) / "auth.db"),
            "NEXUS_DB_PATH": str(Path(tmp) / "app.db"),
        }, clear=False):
            with self.assertRaisesRegex(RuntimeError, "valid Fernet key"):
                validate_runtime_config()

    def test_container_artifacts_use_non_root_and_persistent_volume(self):
        root = Path(__file__).resolve().parents[1]
        dockerfile = (root / "Dockerfile").read_text()
        compose = (root / "compose.yaml").read_text()
        ignore = (root / ".dockerignore").read_text()
        self.assertIn("USER nexus", dockerfile)
        self.assertIn('VOLUME ["/data"]', dockerfile)
        self.assertIn("nexus-data:/data", compose)
        self.assertIn("NEXUS_ENCRYPTION_KEY", compose)
        self.assertIn("users/", ignore)
        self.assertIn(".env", ignore)


if __name__ == "__main__":
    unittest.main()

import sqlite3
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts.nexus_backup import BackupError, create_backup, restore_backup, verify_backup


class BackupRestoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.data = self.root / "data"
        self.user_dir = self.data / "users" / "account-hash"
        self.workspace = self.user_dir / "workspace"
        self.workspace.mkdir(parents=True)
        self.auth_db = self.root / "auth-source.sqlite"
        self.app_db = self.root / "app-source.sqlite"
        self.user_db = self.user_dir / "nexus.db"
        for path, table in ((self.auth_db, "auth_record"), (self.app_db, "app_record"),
                            (self.user_db, "user_record")):
            connection = sqlite3.connect(path)
            try:
                connection.execute(f"CREATE TABLE {table}(value TEXT)")
                connection.execute(f"INSERT INTO {table}(value) VALUES('preserved')")
                connection.commit()
            finally:
                connection.close()
        (self.workspace / "project.txt").write_text("workspace content", encoding="utf-8")
        self.archive = self.root / "nexus-backup.zip"

    def tearDown(self):
        self.temp.cleanup()

    def test_backup_verify_and_restore_preserve_account_data(self):
        result = create_backup(self.archive, self.data, self.auth_db, self.app_db)
        self.assertEqual(result["entries"], 4)
        self.assertEqual(stat.S_IMODE(self.archive.stat().st_mode), 0o600)
        verified = verify_backup(self.archive)
        self.assertTrue(verified["valid"])

        target = self.root / "restored-data"
        restored = restore_backup(self.archive, target, confirm=True)
        self.assertTrue(restored["restored"])
        self.assertEqual((target / "users/account-hash/workspace/project.txt").read_text(),
                         "workspace content")
        for relative, table in (("nexus_auth.db", "auth_record"),
                                ("nexus.db", "app_record"),
                                ("users/account-hash/nexus.db", "user_record")):
            connection = sqlite3.connect(target / relative)
            try:
                self.assertEqual(connection.execute(f"SELECT value FROM {table}").fetchone()[0],
                                 "preserved")
            finally:
                connection.close()
        self.assertIn("NEXUS_ENCRYPTION_KEY", restored["next_step"])

    def test_restore_requires_confirmation_and_refuses_nonempty_target(self):
        create_backup(self.archive, self.data, self.auth_db, self.app_db)
        with self.assertRaisesRegex(BackupError, "--confirm-restore"):
            restore_backup(self.archive, self.root / "target", confirm=False)
        target = self.root / "existing"
        target.mkdir()
        (target / "keep.txt").write_text("do not overwrite")
        with self.assertRaisesRegex(BackupError, "must be empty"):
            restore_backup(self.archive, target, confirm=True)
        self.assertEqual((target / "keep.txt").read_text(), "do not overwrite")

    def test_backup_refuses_output_inside_data_dir(self):
        output = self.user_dir / "backup.zip"
        with self.assertRaisesRegex(BackupError, "outside NEXUS_DATA_DIR"):
            create_backup(output, self.data, self.auth_db, self.app_db)

    def test_verification_rejects_path_traversal_in_manifest(self):
        archive = self.root / "traversal.zip"
        manifest = {
            "format": "nexus-ai-backup", "version": 1,
            "entries": [{"archive_path": "payload/../outside", "restore_path": "../outside",
                         "kind": "file", "role": "account_data", "size_bytes": 1,
                         "sha256": "0" * 64}],
        }
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as destination:
            destination.writestr("manifest.json", __import__("json").dumps(manifest))
            destination.writestr("payload/../outside", b"x")
        with self.assertRaisesRegex(BackupError, "Unsafe path"):
            verify_backup(archive)

    def test_verification_detects_payload_tampering(self):
        create_backup(self.archive, self.data, self.auth_db, self.app_db)
        tampered = self.root / "tampered.zip"
        with zipfile.ZipFile(self.archive, "r") as source:
            entries = {item.filename: source.read(item.filename) for item in source.infolist()}
        entries["payload/users/account-hash/workspace/project.txt"] = b"changed content"
        with zipfile.ZipFile(tampered, "w", compression=zipfile.ZIP_DEFLATED) as destination:
            for name, content in entries.items():
                destination.writestr(name, content)
        with self.assertRaisesRegex(BackupError, "integrity check failed"):
            verify_backup(tampered)


if __name__ == "__main__":
    unittest.main()

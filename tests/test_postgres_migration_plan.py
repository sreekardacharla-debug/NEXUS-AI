import contextlib
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from scripts.postgres_migration_plan import (
    MigrationPlanError,
    build_migration_plan,
    write_plan,
)


class PostgresMigrationPlanTests(unittest.TestCase):
    def _make_database(self, path: Path, schema: str, rows=()):
        path.parent.mkdir(parents=True, exist_ok=True)
        with contextlib.closing(sqlite3.connect(path)) as connection:
            with connection:
                connection.executescript(schema)
                for statement, values in rows:
                    connection.execute(statement, values)

    def test_inventories_auth_app_and_account_databases_without_exporting_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            users = root / "users"
            secret_value = "provider-secret-value-must-not-appear"
            schema = """
                CREATE TABLE accounts(id TEXT PRIMARY KEY, email TEXT COLLATE NOCASE UNIQUE);
                CREATE TABLE jobs(id INTEGER PRIMARY KEY AUTOINCREMENT, payload TEXT NOT NULL);
                CREATE TABLE job_children(id TEXT PRIMARY KEY, job_id INTEGER,
                    FOREIGN KEY(job_id) REFERENCES jobs(id));
                CREATE INDEX idx_jobs_payload ON jobs(payload);
            """
            rows = [("INSERT INTO accounts(id,email) VALUES(?,?)", ("id-1", "person@example.test")),
                    ("INSERT INTO jobs(payload) VALUES(?)", (secret_value,))]
            self._make_database(root / "auth.db", schema)
            self._make_database(root / "app.db", schema, rows)
            self._make_database(users / "hashed-account" / "nexus.db", schema, rows)

            plan = build_migration_plan(root / "auth.db", root / "app.db", users)
            encoded = json.dumps(plan)

            self.assertEqual(plan["format"], "nexus-ai-postgresql-migration-plan")
            self.assertEqual(plan["summary"]["database_count"], 3)
            self.assertEqual(plan["summary"]["table_count"], 9)
            self.assertFalse(plan["data_records_exported"])
            self.assertFalse(plan["source_values_included"])
            self.assertNotIn(secret_value, encoded)
            self.assertNotIn("person@example.test", encoded)
            self.assertTrue(any(x["code"] == "sqlite_autoincrement" for x in plan["schema_review_items"]))
            sample = next(t for t in plan["databases"][1]["tables"] if t["name"] == "accounts")
            self.assertTrue(any(index["unique"] for index in sample["indexes"]))
            self.assertTrue(any(x["code"] == "case_insensitive_collation" for x in plan["schema_review_items"]))
            self.assertTrue(any(x["code"] == "account_tenancy_mapping" for x in plan["readiness_blockers"]))

    def test_rejects_symlinked_account_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "auth.db").touch()
            (root / "app.db").touch()
            users = root / "users" / "account"
            users.mkdir(parents=True)
            target = root / "outside.db"
            with contextlib.closing(sqlite3.connect(target)) as connection:
                with connection:
                    connection.execute("CREATE TABLE safe(id TEXT)")
            (users / "nexus.db").symlink_to(target)
            with self.assertRaises(MigrationPlanError):
                build_migration_plan(root / "auth.db", root / "app.db", root / "users")

    def test_rejects_corrupt_or_non_sqlite_database_without_leaking_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad = root / "sensitive-path.db"
            bad.write_text("not a database", encoding="utf-8")
            with self.assertRaises(MigrationPlanError) as caught:
                build_migration_plan(bad, root / "missing.db", root / "users")
            self.assertNotIn(str(root), str(caught.exception))

    def test_writes_new_plan_with_private_permissions_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path = root / "auth.db"
            self._make_database(db_path, "CREATE TABLE users(id TEXT PRIMARY KEY);")
            plan = build_migration_plan(db_path, root / "missing.db", root / "users")
            output = write_plan(plan, root / "plan.json")
            self.assertTrue(output.is_file())
            self.assertEqual(os.stat(output).st_mode & 0o777, 0o600)
            with self.assertRaises(MigrationPlanError):
                write_plan(plan, output)


if __name__ == "__main__":
    unittest.main()

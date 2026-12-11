"""Tests for the explicit, dry-run-first auth migration utility."""
import contextlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import migrate_auth_sqlite_to_postgres as migration


AUTH_SCHEMA = """
CREATE TABLE users (
 id TEXT PRIMARY KEY, email TEXT NOT NULL, password_hash TEXT NOT NULL,
 created_at INTEGER NOT NULL, disabled INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE sessions (
 token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, expires_at INTEGER NOT NULL,
 created_at INTEGER NOT NULL, FOREIGN KEY(user_id) REFERENCES users(id)
);
CREATE TABLE auth_rate_limits (
 bucket TEXT PRIMARY KEY, window_started INTEGER NOT NULL,
 attempt_count INTEGER NOT NULL DEFAULT 0, blocked_until INTEGER NOT NULL DEFAULT 0,
 updated_at INTEGER NOT NULL
);
"""


class Cursor:
    def __init__(self, row=None, rows=None):
        self._row = row
        self._rows = list(rows or [])
    def fetchone(self):
        return self._row
    def fetchmany(self, size):
        batch, self._rows = self._rows[:size], self._rows[size:]
        return batch


class FakeTarget:
    def __init__(self, initial=None, corrupt_table=None):
        self.tables = {"users": [], "sessions": [], "auth_rate_limits": []}
        if initial:
            self.tables[initial].append(("existing",))
        self.statements = []
        self.corrupt_table = corrupt_table
    def execute(self, sql, parameters=()):
        self.statements.append((sql, parameters))
        upper = sql.strip().upper()
        if upper.startswith("SELECT COUNT(*) AS COUNT FROM"):
            table = sql.split('"')[1]
            return Cursor({"count": len(self.tables[table])})
        if upper.startswith("INSERT INTO"):
            table = sql.split('"')[1]
            values = tuple(parameters)
            if table == self.corrupt_table and values:
                values = (*values[:-1], not values[-1] if isinstance(values[-1], bool) else str(values[-1]) + "-corrupt")
            self.tables[table].append(values)
            return Cursor()
        if upper.startswith("SELECT ") and " ORDER BY " in upper:
            table = sql.split('"')[1]
            columns = sql.split("SELECT ", 1)[1].split(" FROM ", 1)[0].replace('"', '').split(", ")
            rows = [dict(zip(columns, values)) for values in self.tables[table]]
            rows.sort(key=lambda row: row[sql.split('ORDER BY "')[1].split('"')[0]])
            return Cursor(rows=rows)
        return Cursor()


class AuthPostgresMigrationTests(unittest.TestCase):
    def _source(self, path: Path, include_rate_limits=True):
        with contextlib.closing(sqlite3.connect(path)) as connection, connection:
            connection.executescript(AUTH_SCHEMA if include_rate_limits else AUTH_SCHEMA.replace(
                "CREATE TABLE auth_rate_limits (\n bucket TEXT PRIMARY KEY, window_started INTEGER NOT NULL,\n attempt_count INTEGER NOT NULL DEFAULT 0, blocked_until INTEGER NOT NULL DEFAULT 0,\n updated_at INTEGER NOT NULL\n);", ""))
            connection.execute("INSERT INTO users VALUES(?,?,?,?,?)",
                               ("user-1", "user@example.test", "pbkdf-hash-secret", 10, 0))
            connection.execute("INSERT INTO sessions VALUES(?,?,?,?)", ("hashed-token", "user-1", 999999, 20))
            if include_rate_limits:
                connection.execute("INSERT INTO auth_rate_limits VALUES(?,?,?,?,?)", ("bucket-hash", 30, 2, 0, 40))

    def test_default_dry_run_reports_counts_only_and_never_connects(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "auth.sqlite"
            self._source(source)
            with patch.object(migration, "connect_auth_database", side_effect=AssertionError("unexpected connect")):
                result = migration.migrate(source)
        self.assertEqual(result["status"], "dry_run")
        self.assertEqual(result["record_counts"], {"users": 1, "sessions": 1, "auth_rate_limits": 1})
        self.assertFalse(result["record_values_included"])
        self.assertNotIn("pbkdf-hash-secret", repr(result))
        self.assertNotIn("hashed-token", repr(result))

    def test_apply_requires_explicit_confirmation_phrase(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "auth.sqlite"
            self._source(source)
            with patch.dict("os.environ", {"NEXUS_AUTH_DATABASE_URL": "postgresql://user:secret@localhost/db"}):
                with self.assertRaisesRegex(migration.AuthMigrationError, "--confirm-migration"):
                    migration.migrate(source, apply=True, confirmation="")

    def test_apply_copies_rows_and_verifies_counts_in_one_transaction(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "auth.sqlite"
            self._source(source)
            target = FakeTarget()
            @contextlib.contextmanager
            def connect(_dsn):
                yield target
            with patch.dict("os.environ", {"NEXUS_AUTH_DATABASE_URL": "postgresql://user:secret@localhost/db"}), \
                 patch.object(migration, "connect_auth_database", connect), \
                 patch.object(migration, "init_postgres_auth_schema"):
                result = migration.migrate(source, apply=True, confirmation=migration.CONFIRMATION)
        self.assertEqual(result["status"], "migrated_and_verified")
        self.assertEqual(result["records_copied"], {"users": 1, "sessions": 1, "auth_rate_limits": 1})
        self.assertEqual(len(target.tables["users"]), 1)
        self.assertEqual(target.tables["users"][0][-1], False)
        self.assertEqual(len(target.tables["sessions"]), 1)
        self.assertEqual(len(target.tables["auth_rate_limits"]), 1)
        self.assertTrue(result["content_verified"])
        self.assertEqual(result["content_verified_tables"], ["users", "sessions", "auth_rate_limits"])
        self.assertNotIn("pbkdf-hash-secret", repr(result))

    def test_content_mismatch_rolls_back_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "auth.sqlite"
            self._source(source)
            target = FakeTarget(corrupt_table="users")
            @contextlib.contextmanager
            def connect(_dsn):
                yield target
            with patch.dict("os.environ", {"NEXUS_AUTH_DATABASE_URL": "postgresql://user:secret@localhost/db"}), \
                 patch.object(migration, "connect_auth_database", connect), \
                 patch.object(migration, "init_postgres_auth_schema"):
                with self.assertRaisesRegex(migration.AuthMigrationError, "content verification failed"):
                    migration.migrate(source, apply=True, confirmation=migration.CONFIRMATION)
        self.assertEqual(len(target.tables["users"]), 1)

    def test_nonempty_target_is_refused_before_copying(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "auth.sqlite"
            self._source(source)
            target = FakeTarget(initial="users")
            @contextlib.contextmanager
            def connect(_dsn):
                yield target
            with patch.dict("os.environ", {"NEXUS_AUTH_DATABASE_URL": "postgresql://user:secret@localhost/db"}), \
                 patch.object(migration, "connect_auth_database", connect), \
                 patch.object(migration, "init_postgres_auth_schema"):
                with self.assertRaisesRegex(migration.AuthMigrationError, "not empty"):
                    migration.migrate(source, apply=True, confirmation=migration.CONFIRMATION)
        self.assertEqual(len(target.tables["users"]), 1)
        self.assertEqual(len(target.tables["sessions"]), 0)

    def test_missing_optional_rate_limit_table_is_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "auth.sqlite"
            self._source(source, include_rate_limits=False)
            result = migration.inspect_source(source)
        self.assertEqual(result["record_counts"]["auth_rate_limits"], 0)

    def test_case_insensitive_duplicate_emails_are_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "auth.sqlite"
            self._source(source)
            with contextlib.closing(sqlite3.connect(source)) as connection, connection:
                connection.execute("INSERT INTO users VALUES(?,?,?,?,?)",
                                   ("user-2", "USER@example.test", "another-hash", 11, 0))
            with self.assertRaisesRegex(migration.AuthMigrationError, "case-insensitively"):
                migration.inspect_source(source)

    def test_orphan_session_records_are_blocked_even_without_source_foreign_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "auth.sqlite"
            with contextlib.closing(sqlite3.connect(source)) as connection, connection:
                connection.executescript("""
                    CREATE TABLE users(id TEXT PRIMARY KEY,email TEXT NOT NULL,password_hash TEXT NOT NULL,created_at INTEGER NOT NULL,disabled INTEGER NOT NULL DEFAULT 0);
                    CREATE TABLE sessions(token_hash TEXT PRIMARY KEY,user_id TEXT NOT NULL,expires_at INTEGER NOT NULL,created_at INTEGER NOT NULL);
                    CREATE TABLE auth_rate_limits(bucket TEXT PRIMARY KEY,window_started INTEGER NOT NULL,attempt_count INTEGER NOT NULL DEFAULT 0,blocked_until INTEGER NOT NULL DEFAULT 0,updated_at INTEGER NOT NULL);
                """)
                connection.execute("INSERT INTO users VALUES(?,?,?,?,?)", ("user-1", "person@example.test", "hash", 10, 0))
                connection.execute("INSERT INTO sessions VALUES(?,?,?,?)", ("orphan-token-hash", "missing-user", 999999, 21))
            with self.assertRaisesRegex(migration.AuthMigrationError, "without a matching user"):
                migration.inspect_source(source)

    def test_rejects_symlinked_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real = root / "real.sqlite"
            self._source(real)
            link = root / "link.sqlite"
            link.symlink_to(real)
            with self.assertRaisesRegex(migration.AuthMigrationError, "symlink"):
                migration.inspect_source(link)

    def test_additional_unknown_columns_require_manual_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "auth.sqlite"
            self._source(source)
            with contextlib.closing(sqlite3.connect(source)) as connection, connection:
                connection.execute("ALTER TABLE users ADD COLUMN unreviewed TEXT")
            with self.assertRaisesRegex(migration.AuthMigrationError, "additional columns"):
                migration.inspect_source(source)


if __name__ == "__main__":
    unittest.main()

"""PostgreSQL authentication adapter tests (no live database required)."""
import os
import sys
import types
import unittest
from unittest.mock import patch

from app import auth
from app.postgres_auth import (
    PostgresAuthConfigurationError,
    PostgresAuthConnection,
    _connection_options,
    auth_backend_name,
    init_postgres_auth_schema,
    qmark_to_pyformat,
)


class FakeCursor:
    def __init__(self, row=None, rowcount=1):
        self._row = row
        self.rowcount = rowcount

    def fetchone(self):
        return self._row

    def fetchall(self):
        return []


class FakePostgresConnection:
    def __init__(self, row=None, failure=None):
        self.row = row
        self.failure = failure
        self.calls = []
        self.commits = 0
        self.rollbacks = 0
        self.closed = False

    def execute(self, sql, params=None):
        self.calls.append((sql, params))
        if self.failure:
            raise self.failure
        return FakeCursor(self.row)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = True


class FakePsycopgModule(types.ModuleType):
    class IntegrityError(Exception):
        pass

    def __init__(self, connection):
        super().__init__("psycopg")
        self._connection = connection
        self.kwargs = None
        self.rows = types.ModuleType("psycopg.rows")
        self.rows.dict_row = object()

    def connect(self, dsn, **kwargs):
        self.kwargs = (dsn, kwargs)
        return self._connection


class PostgreSQLAuthBackendTests(unittest.TestCase):
    def test_qmark_translation_ignores_string_literals_and_sql_comments(self):
        sql = "SELECT '?' AS literal, col FROM t WHERE a=? AND b=\"?\" -- ? ignored\nAND c=? /* ? ignored */"
        self.assertEqual(
            qmark_to_pyformat(sql),
            "SELECT '?' AS literal, col FROM t WHERE a=%s AND b=\"?\" -- ? ignored\nAND c=%s /* ? ignored */",
        )

    def test_auth_database_status_checks_connection_and_returns_only_backend_metadata(self):
        class Probe:
            def __init__(self):
                self.queries = []
            def execute(self, sql, parameters=()):
                self.queries.append(sql)
        probe = Probe()
        @__import__("contextlib").contextmanager
        def fake_connection():
            yield probe
        with patch("app.auth._auth_conn", fake_connection), \
             patch.dict(os.environ, {"NEXUS_AUTH_DATABASE_URL": "postgresql://user:secret@localhost/nexus"}, clear=False):
            result = auth.auth_database_status()
        self.assertEqual(probe.queries, ["SELECT 1"])
        self.assertEqual(result, {"backend": "postgresql", "reachable": True})
        self.assertNotIn("secret", repr(result))

    def test_backend_defaults_to_sqlite_without_a_url(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(auth_backend_name(), "sqlite")

    def test_invalid_postgres_url_is_rejected_without_echoing_it(self):
        with patch.dict(os.environ, {"NEXUS_ENV": "development"}, clear=False):
            with self.assertRaises(PostgresAuthConfigurationError):
                _connection_options("https://user:secret@example.test/db")

    def test_postgres_schema_name_is_restricted_to_safe_identifiers(self):
        from app.postgres_auth import postgres_auth_schema
        with patch.dict(os.environ, {"NEXUS_AUTH_PG_SCHEMA": 'nexus";DROP SCHEMA public;--'}, clear=False):
            with self.assertRaises(PostgresAuthConfigurationError):
                postgres_auth_schema()
        with patch.dict(os.environ, {"NEXUS_AUTH_PG_SCHEMA": "nexus_auth_test"}, clear=False):
            self.assertEqual(postgres_auth_schema(), "nexus_auth_test")

    def test_production_remote_postgres_requires_tls(self):
        with patch.dict(os.environ, {
            "NEXUS_ENV": "production",
            "NEXUS_AUTH_PG_SSLMODE": "prefer",
        }, clear=False):
            with self.assertRaises(PostgresAuthConfigurationError):
                _connection_options("postgresql://user:secret@db.example.test/nexus")

    def test_connection_commits_and_closes_on_success(self):
        raw = FakePostgresConnection()
        module = FakePsycopgModule(raw)
        with patch.dict(sys.modules, {"psycopg": module, "psycopg.rows": module.rows}), \
             patch.dict(os.environ, {"NEXUS_ENV": "development"}, clear=False):
            from app.postgres_auth import connect_auth_database
            with connect_auth_database("postgresql://user:secret@localhost/nexus") as connection:
                connection.execute("SELECT * FROM users WHERE email=?", ("a@example.test",))
        self.assertEqual(raw.commits, 1)
        self.assertEqual(raw.rollbacks, 0)
        self.assertTrue(raw.closed)
        self.assertEqual(raw.calls[0][0], 'SET search_path TO "nexus_auth"')
        self.assertEqual(raw.calls[1][0], "SELECT * FROM users WHERE email=%s")
        self.assertEqual(raw.calls[1][1], ("a@example.test",))
        self.assertIs(module.kwargs[1]["row_factory"], module.rows.dict_row)

    def test_connection_rolls_back_and_closes_on_exception(self):
        raw = FakePostgresConnection()
        module = FakePsycopgModule(raw)
        with patch.dict(sys.modules, {"psycopg": module, "psycopg.rows": module.rows}), \
             patch.dict(os.environ, {"NEXUS_ENV": "development"}, clear=False):
            from app.postgres_auth import connect_auth_database
            with self.assertRaisesRegex(ValueError, "expected"):
                with connect_auth_database("postgresql://user:secret@localhost/nexus"):
                    raise ValueError("expected")
        self.assertEqual(raw.commits, 0)
        self.assertEqual(raw.rollbacks, 1)
        self.assertTrue(raw.closed)

    def test_postgres_auth_schema_is_idempotent_and_case_insensitive(self):
        raw = FakePostgresConnection()
        connection = PostgresAuthConnection(raw)
        init_postgres_auth_schema(connection)
        sql = "\n".join(statement for statement, _ in raw.calls)
        self.assertIn('CREATE SCHEMA IF NOT EXISTS "nexus_auth"', sql)
        self.assertIn('SET search_path TO "nexus_auth"', sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS users", sql)
        self.assertIn("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_lower ON users (LOWER(email))", sql)
        self.assertIn("REFERENCES users(id) ON DELETE CASCADE", sql)
        self.assertEqual(len(raw.calls), 9)

    def test_login_uses_case_insensitive_query_for_both_backends(self):
        password_hash = auth._password_hash("correct horse battery staple")
        raw = FakePostgresConnection({
            "id": "user-1", "email": "person@example.test",
            "password_hash": password_hash, "disabled": False,
        })
        module = FakePsycopgModule(raw)
        with patch.dict(sys.modules, {"psycopg": module, "psycopg.rows": module.rows}), \
             patch.dict(os.environ, {
                 "NEXUS_ENV": "development",
                 "NEXUS_AUTH_DATABASE_URL": "postgresql://user:secret@localhost/nexus",
             }, clear=False):
            token, account = auth.login_account("PERSON@example.test", "correct horse battery staple")
        self.assertTrue(token)
        self.assertEqual(account["id"], "user-1")
        login_sql = next(sql for sql, _ in raw.calls if "LOWER(email)=LOWER(%s)" in sql)
        login_parameters = next(params for sql, params in raw.calls if "LOWER(email)=LOWER(%s)" in sql)
        self.assertIn("LOWER(email)=LOWER(%s)", login_sql)
        self.assertEqual(login_parameters, ("PERSON@example.test",))
        self.assertTrue(raw.closed)

    def test_register_account_maps_postgres_unique_violation_to_conflict(self):
        raw = FakePostgresConnection(failure=FakePsycopgModule.IntegrityError("duplicate key"))
        module = FakePsycopgModule(raw)
        with patch.dict(sys.modules, {"psycopg": module, "psycopg.rows": module.rows}), \
             patch.dict(os.environ, {
                 "NEXUS_ENV": "development",
                 "NEXUS_AUTH_DATABASE_URL": "postgresql://user:secret@localhost/nexus",
             }, clear=False), \
             patch.object(auth, "REGISTRATION_ENABLED", True):
            from fastapi import HTTPException
            with self.assertRaises(HTTPException) as caught:
                auth.register_account("duplicate@example.test", "a-long-password-123")
        self.assertEqual(caught.exception.status_code, 409)
        self.assertTrue(raw.closed)
        self.assertEqual(raw.rollbacks, 1)

    def test_auth_schema_initialization_selects_postgres_backend(self):
        raw = FakePostgresConnection()
        module = FakePsycopgModule(raw)
        with patch.dict(sys.modules, {"psycopg": module, "psycopg.rows": module.rows}), \
             patch.dict(os.environ, {
                 "NEXUS_ENV": "development",
                 "NEXUS_AUTH_DATABASE_URL": "postgresql://user:secret@localhost/nexus",
             }, clear=False):
            auth.init_auth_db()
        self.assertEqual(len(raw.calls), 10)
        self.assertEqual(raw.commits, 1)
        self.assertTrue(raw.closed)

    def test_postgres_failed_login_counter_uses_single_atomic_upsert(self):
        raw = FakePostgresConnection()
        module = FakePsycopgModule(raw)
        with patch.dict(sys.modules, {"psycopg": module, "psycopg.rows": module.rows}), \
             patch.dict(os.environ, {
                 "NEXUS_ENV": "development",
                 "NEXUS_AUTH_DATABASE_URL": "postgresql://user:secret@localhost/nexus",
             }, clear=False):
            auth.record_login_attempt("host|person@example.test", False, now=1000, limit=4)
        self.assertEqual(len(raw.calls), 2)
        sql, parameters = raw.calls[1]
        self.assertIn("ON CONFLICT(bucket) DO UPDATE SET", sql)
        self.assertIn("attempt_count=CASE", sql)
        self.assertNotIn("SELECT", sql.upper())
        self.assertEqual(len(parameters), 11)
        self.assertTrue(raw.closed)

    def test_postgres_connection_failure_never_echoes_dsn(self):
        module = FakePsycopgModule(FakePostgresConnection())
        def fail_connect(*args, **kwargs):
            raise RuntimeError("failed postgres://user:secret@db.example/nexus")
        module.connect = fail_connect
        with patch.dict(sys.modules, {"psycopg": module, "psycopg.rows": module.rows}), \
             patch.dict(os.environ, {"NEXUS_ENV": "development"}, clear=False):
            from app.postgres_auth import connect_auth_database
            with self.assertRaises(RuntimeError) as caught:
                with connect_auth_database("postgresql://user:secret@localhost/nexus"):
                    pass
        self.assertNotIn("secret", str(caught.exception))
        self.assertNotIn("db.example", str(caught.exception))


if __name__ == "__main__":
    unittest.main()

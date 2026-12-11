"""Optional PostgreSQL connection support for NEXUS AI authentication storage.

The application workspace databases remain SQLite in this release. This module
contains only the shared authentication database adapter and deliberately does
not emulate SQLite schema or SQL behaviour for the much larger workspace layer.
"""
from __future__ import annotations

import os
import re
from contextlib import contextmanager
from urllib.parse import urlparse
from typing import Any, Iterator


class PostgresAuthConfigurationError(RuntimeError):
    """Raised when PostgreSQL authentication configuration is unsafe/invalid."""


def postgres_auth_url() -> str:
    return os.getenv("NEXUS_AUTH_DATABASE_URL", "").strip()


def auth_backend_name() -> str:
    return "postgresql" if postgres_auth_url() else "sqlite"


def postgres_auth_schema() -> str:
    """Return a safely validated, dedicated PostgreSQL auth schema name."""
    schema = os.getenv("NEXUS_AUTH_PG_SCHEMA", "nexus_auth").strip()
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", schema):
        raise PostgresAuthConfigurationError(
            "NEXUS_AUTH_PG_SCHEMA must be a lowercase PostgreSQL identifier (1–63 characters)."
        )
    return schema


def _connection_options(dsn: str) -> dict[str, Any]:
    parsed = urlparse(dsn)
    if parsed.scheme not in {"postgres", "postgresql"} or not parsed.hostname:
        raise PostgresAuthConfigurationError(
            "NEXUS_AUTH_DATABASE_URL must be a PostgreSQL connection URL."
        )
    environment = os.getenv("NEXUS_ENV", "development").strip().lower()
    default_sslmode = "require" if environment in {"production", "prod"} else "prefer"
    sslmode = os.getenv("NEXUS_AUTH_PG_SSLMODE", default_sslmode).strip().lower()
    allowed = {"disable", "allow", "prefer", "require", "verify-ca", "verify-full"}
    if sslmode not in allowed:
        raise PostgresAuthConfigurationError("NEXUS_AUTH_PG_SSLMODE is not a supported PostgreSQL SSL mode.")
    if environment in {"production", "prod"} and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        if sslmode not in {"require", "verify-ca", "verify-full"}:
            raise PostgresAuthConfigurationError(
                "Production PostgreSQL authentication connections must use TLS."
            )
    try:
        connect_timeout = int(os.getenv("NEXUS_AUTH_PG_CONNECT_TIMEOUT", "5"))
    except ValueError as exc:
        raise PostgresAuthConfigurationError("NEXUS_AUTH_PG_CONNECT_TIMEOUT must be an integer.") from exc
    connect_timeout = max(2, min(connect_timeout, 30))
    return {
        "connect_timeout": connect_timeout,
        "sslmode": sslmode,
        "application_name": "NEXUS AI authentication",
    }


def qmark_to_pyformat(sql: str) -> str:
    """Translate DB-API qmark placeholders without touching SQL literals/comments."""
    output: list[str] = []
    index = 0
    state = "normal"
    while index < len(sql):
        char = sql[index]
        nxt = sql[index + 1] if index + 1 < len(sql) else ""
        if state == "normal":
            if char == "'":
                state = "single"
                output.append(char)
            elif char == '"':
                state = "double"
                output.append(char)
            elif char == "-" and nxt == "-":
                state = "line_comment"
                output.extend((char, nxt))
                index += 1
            elif char == "/" and nxt == "*":
                state = "block_comment"
                output.extend((char, nxt))
                index += 1
            elif char == "?":
                output.append("%s")
            else:
                output.append(char)
        elif state == "single":
            output.append(char)
            if char == "'":
                if nxt == "'":
                    output.append(nxt)
                    index += 1
                else:
                    state = "normal"
        elif state == "double":
            output.append(char)
            if char == '"':
                if nxt == '"':
                    output.append(nxt)
                    index += 1
                else:
                    state = "normal"
        elif state == "line_comment":
            output.append(char)
            if char == "\n":
                state = "normal"
        else:  # block_comment
            output.append(char)
            if char == "*" and nxt == "/":
                output.append(nxt)
                index += 1
                state = "normal"
        index += 1
    return "".join(output)


class PostgresAuthConnection:
    """Small DB-API bridge for the authentication module's qmark SQL statements."""

    def __init__(self, connection: Any):
        self._connection = connection

    def execute(self, sql: str, parameters: Any = ()):
        translated = qmark_to_pyformat(sql)
        if parameters is None or parameters == ():
            return self._connection.execute(translated)
        return self._connection.execute(translated, parameters)

    def commit(self) -> None:
        self._connection.commit()

    def rollback(self) -> None:
        self._connection.rollback()

    def close(self) -> None:
        self._connection.close()


@contextmanager
def connect_auth_database(dsn: str) -> Iterator[PostgresAuthConnection]:
    """Open a short-lived PostgreSQL auth connection with explicit transaction semantics."""
    options = _connection_options(dsn)
    schema = postgres_auth_schema()
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError:
        raise RuntimeError(
            "PostgreSQL authentication is configured but the psycopg driver is not installed."
        ) from None
    try:
        raw_connection = psycopg.connect(dsn, row_factory=dict_row, **options)
    except Exception:
        # Driver exceptions may include the full connection URL, including its password.
        raise RuntimeError("Could not connect to the PostgreSQL authentication database; connection details were redacted.") from None
    connection = PostgresAuthConnection(raw_connection)
    try:
        connection.execute(f'SET search_path TO "{schema}"')
        yield connection
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_postgres_auth_schema(connection: PostgresAuthConnection) -> None:
    """Create a dedicated PostgreSQL auth schema and its tables idempotently."""
    schema = postgres_auth_schema()
    connection.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
    connection.execute(f'SET search_path TO "{schema}"')
    statements = (
        """CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            email TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            created_at BIGINT NOT NULL,
            disabled BOOLEAN NOT NULL DEFAULT FALSE
        )""",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_lower ON users (LOWER(email))",
        """CREATE TABLE IF NOT EXISTS sessions (
            token_hash TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            expires_at BIGINT NOT NULL,
            created_at BIGINT NOT NULL
        )""",
        "CREATE INDEX IF NOT EXISTS idx_sessions_expiry ON sessions(expires_at)",
        "CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id)",
        """CREATE TABLE IF NOT EXISTS auth_rate_limits (
            bucket TEXT PRIMARY KEY,
            window_started BIGINT NOT NULL,
            attempt_count BIGINT NOT NULL DEFAULT 0,
            blocked_until BIGINT NOT NULL DEFAULT 0,
            updated_at BIGINT NOT NULL
        )""",
        "CREATE INDEX IF NOT EXISTS idx_auth_rate_updated ON auth_rate_limits(updated_at)",
    )
    for statement in statements:
        connection.execute(statement)


def is_integrity_error(error: BaseException) -> bool:
    """Recognise unique/constraint violations for either supported auth backend."""
    try:
        import psycopg
        postgres_error = isinstance(error, psycopg.IntegrityError)
    except ImportError:
        postgres_error = False
    return postgres_error

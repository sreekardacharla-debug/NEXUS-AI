#!/usr/bin/env python3
"""Safely migrate NEXUS AI authentication records from SQLite to PostgreSQL.

Default mode is read-only and reports table counts/schema checks only. Applying
requires --apply plus --confirm-migration MIGRATE_AUTH_DATA. The PostgreSQL
transaction is rolled back on any failure. Workspace/account databases are not
part of this utility.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

from app.postgres_auth import connect_auth_database, init_postgres_auth_schema, postgres_auth_url

TABLE_COLUMNS = {
    "users": ("id", "email", "password_hash", "created_at", "disabled"),
    "sessions": ("token_hash", "user_id", "expires_at", "created_at"),
    "auth_rate_limits": ("bucket", "window_started", "attempt_count", "blocked_until", "updated_at"),
}
OPTIONAL_TABLES = {"auth_rate_limits"}
PRIMARY_KEYS = {"users": "id", "sessions": "token_hash", "auth_rate_limits": "bucket"}
CONFIRMATION = "MIGRATE_AUTH_DATA"


class AuthMigrationError(RuntimeError):
    """Raised when a safe authentication migration cannot proceed."""


def _open_source(path: Path) -> sqlite3.Connection:
    if path.is_symlink() or not path.is_file():
        raise AuthMigrationError("SQLite authentication source must be an existing regular file, not a symlink.")
    try:
        connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection
    except sqlite3.Error as exc:
        raise AuthMigrationError(f"Could not open the SQLite authentication source ({type(exc).__name__}).") from None


def _inspect_connection(connection: sqlite3.Connection) -> dict[str, Any]:
    """Validate an already-open source and return counts/schema metadata only."""
    integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
    if integrity != "ok":
        raise AuthMigrationError("SQLite authentication source failed its integrity check.")
    violations = connection.execute("PRAGMA foreign_key_check").fetchall()
    if violations:
        raise AuthMigrationError("SQLite authentication source contains foreign-key violations.")
    existing = {
        str(row[0]) for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    }
    for table in ("users", "sessions"):
        if table not in existing:
            raise AuthMigrationError(f"Required authentication table is missing: {table}.")

    counts: dict[str, int] = {}
    for table, expected in TABLE_COLUMNS.items():
        if table not in existing:
            if table in OPTIONAL_TABLES:
                counts[table] = 0
                continue
            raise AuthMigrationError(f"Required authentication table is missing: {table}.")
        columns = {str(row[1]) for row in connection.execute(f'PRAGMA table_info("{table}")')}
        if set(expected) - columns:
            raise AuthMigrationError(f"Authentication table {table} is missing required columns.")
        if columns - set(expected):
            raise AuthMigrationError(f"Authentication table {table} has additional columns requiring manual review.")
        counts[table] = int(connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0])

    orphan_sessions = int(connection.execute(
        "SELECT COUNT(*) FROM sessions s LEFT JOIN users u ON u.id=s.user_id WHERE u.id IS NULL"
    ).fetchone()[0])
    if orphan_sessions:
        raise AuthMigrationError("Authentication source contains sessions without a matching user.")
    duplicate_emails = int(connection.execute(
        "SELECT COUNT(*) FROM (SELECT LOWER(email) FROM users GROUP BY LOWER(email) HAVING COUNT(*)>1)"
    ).fetchone()[0])
    if duplicate_emails:
        raise AuthMigrationError("Authentication source contains email addresses that collide case-insensitively.")
    return {
        "format": "nexus-ai-auth-migration-plan",
        "format_version": 1,
        "source_backend": "sqlite",
        "destination_backend": "postgresql",
        "source_integrity": "ok",
        "source_foreign_key_violations": 0,
        "orphan_sessions": orphan_sessions,
        "case_insensitive_email_collisions": duplicate_emails,
        "record_counts": counts,
        "total_records": sum(counts.values()),
        "record_values_included": False,
        "secrets_or_credentials_included": False,
        "workspace_databases_included": False,
        "apply_required": True,
    }


def _canonical_row(table: str, columns: tuple[str, ...], row: Any) -> bytes:
    """Encode one row consistently across SQLite and PostgreSQL DB-API results."""
    if hasattr(row, "keys"):
        values = [row[column] for column in columns]
    else:
        values = list(row)
    if table == "users":
        # SQLite stores disabled as 0/1 while PostgreSQL stores a BOOLEAN.
        values[columns.index("disabled")] = bool(values[columns.index("disabled")])
    return json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"


def _update_digest(digest: Any, table: str, columns: tuple[str, ...], rows: Any) -> int:
    count = 0
    for row in rows:
        digest.update(_canonical_row(table, columns, row))
        count += 1
    return count


def _fetch_batches(cursor: Any, size: int = 250):
    while True:
        batch = cursor.fetchmany(size)
        if not batch:
            break
        yield batch


def inspect_source(path: Path) -> dict[str, Any]:
    """Validate the source and return counts/schema metadata without row values."""
    connection = _open_source(path)
    try:
        connection.execute("BEGIN")
        return _inspect_connection(connection)
    finally:
        connection.close()


def migrate(path: Path, *, apply: bool = False, confirmation: str = "") -> dict[str, Any]:
    if not apply:
        plan = inspect_source(path)
        return {**plan, "status": "dry_run", "records_copied": 0}
    if confirmation != CONFIRMATION:
        raise AuthMigrationError(f"Applying requires --confirm-migration {CONFIRMATION}.")
    dsn = postgres_auth_url()
    if not dsn:
        raise AuthMigrationError("NEXUS_AUTH_DATABASE_URL must be configured for PostgreSQL migration.")

    # Keep one read-only SQLite snapshot open throughout inspection and copy.
    source = _open_source(path)
    copied = {table: 0 for table in TABLE_COLUMNS}
    source_digests = {table: hashlib.sha256() for table in TABLE_COLUMNS}
    try:
        source.execute("BEGIN")
        plan = _inspect_connection(source)
        existing_source_tables = {
            str(row[0]) for row in source.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        with connect_auth_database(dsn) as target:
            init_postgres_auth_schema(target)
            target_counts = {}
            for table in TABLE_COLUMNS:
                target_counts[table] = int(
                    target.execute(f'SELECT COUNT(*) AS count FROM "{table}"').fetchone()["count"]
                )
            if any(target_counts.values()):
                raise AuthMigrationError(
                    "PostgreSQL authentication target is not empty; migration stopped without overwriting records."
                )

            for table, columns in TABLE_COLUMNS.items():
                if table not in existing_source_tables:
                    continue
                primary_key = PRIMARY_KEYS[table]
                cursor = source.execute(
                    f'SELECT {", ".join(columns)} FROM "{table}" ORDER BY "{primary_key}" COLLATE BINARY'
                )
                placeholders = ",".join("?" for _ in columns)
                insert_sql = f'INSERT INTO "{table}" ({", ".join(columns)}) VALUES ({placeholders})'
                for batch in _fetch_batches(cursor):
                    for row in batch:
                        values = [row[column] for column in columns]
                        if table == "users":
                            values[columns.index("disabled")] = bool(values[columns.index("disabled")])
                        target.execute(insert_sql, tuple(values))
                    copied[table] += _update_digest(source_digests[table], table, columns, batch)

            verified = {}
            content_verified = []
            for table, expected_count in plan["record_counts"].items():
                actual_count = int(
                    target.execute(f'SELECT COUNT(*) AS count FROM "{table}"').fetchone()["count"]
                )
                verified[table] = actual_count
                if actual_count != expected_count:
                    raise AuthMigrationError(f"PostgreSQL row-count verification failed for {table}.")
                columns = TABLE_COLUMNS[table]
                primary_key = PRIMARY_KEYS[table]
                destination_cursor = target.execute(
                    f'SELECT {", ".join(columns)} FROM "{table}" ORDER BY "{primary_key}" COLLATE \"C\"'
                )
                destination_digest = hashlib.sha256()
                destination_count = 0
                for batch in _fetch_batches(destination_cursor):
                    destination_count += _update_digest(destination_digest, table, columns, batch)
                if destination_count != expected_count or destination_digest.digest() != source_digests[table].digest():
                    raise AuthMigrationError(f"PostgreSQL content verification failed for {table}.")
                content_verified.append(table)
            if copied != plan["record_counts"]:
                raise AuthMigrationError("Copied row counts do not match the validated source counts.")
        # connect_auth_database commits only after all row-count checks succeed.
        return {
            **plan,
            "status": "migrated_and_verified",
            "records_copied": copied,
            "destination_record_counts": verified,
            "content_verified_tables": content_verified,
            "content_verified": True,
        }
    finally:
        source.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Migrate NEXUS AI SQLite auth records to PostgreSQL (dry-run by default)."
    )
    parser.add_argument("--source", default="", help="SQLite auth DB path (defaults to configured NEXUS_AUTH_DB).")
    parser.add_argument("--apply", action="store_true", help="Perform the migration inside one PostgreSQL transaction.")
    parser.add_argument("--confirm-migration", default="", help=f"Required confirmation text: {CONFIRMATION}.")
    args = parser.parse_args(argv)
    from app.auth import AUTH_DB
    source = Path(args.source).expanduser() if args.source else AUTH_DB
    try:
        result = migrate(source, apply=args.apply, confirmation=args.confirm_migration)
    except AuthMigrationError as exc:
        print(json.dumps({"status": "blocked", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    except Exception as exc:
        # Driver exceptions can contain connection strings or SQL parameters.
        print(json.dumps({
            "status": "failed",
            "error_type": type(exc).__name__,
            "error": "Migration failed; sensitive connection details were suppressed.",
        }), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Shared SQLite connection settings for reliable single-instance operation."""
import sqlite3

BUSY_TIMEOUT_MS = 10_000


def configure_connection(connection: sqlite3.Connection) -> sqlite3.Connection:
    """Apply safe per-connection settings; does not change persistent journal mode."""
    connection.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA synchronous=NORMAL")
    return connection


def enable_wal(connection: sqlite3.Connection) -> None:
    """Enable WAL during database initialization, not on every request connection."""
    mode = connection.execute("PRAGMA journal_mode=WAL").fetchone()
    if not mode or str(mode[0]).lower() != "wal":
        raise RuntimeError("SQLite could not enable WAL journal mode.")

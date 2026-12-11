import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.sqlite_runtime import BUSY_TIMEOUT_MS, configure_connection, enable_wal


class SQLiteRuntimeTests(unittest.TestCase):
    def test_connection_settings_enable_busy_timeout_and_foreign_keys(self):
        connection = configure_connection(sqlite3.connect(':memory:'))
        self.assertEqual(connection.execute('PRAGMA busy_timeout').fetchone()[0], BUSY_TIMEOUT_MS)
        self.assertEqual(connection.execute('PRAGMA foreign_keys').fetchone()[0], 1)
        connection.close()

    def test_wal_is_enabled_and_persistent(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'runtime.db'
            connection = configure_connection(sqlite3.connect(path))
            enable_wal(connection)
            self.assertEqual(connection.execute('PRAGMA journal_mode').fetchone()[0].lower(), 'wal')
            connection.close()

    def test_foreign_key_constraints_are_enforced(self):
        connection = configure_connection(sqlite3.connect(':memory:'))
        connection.execute('CREATE TABLE parent(id INTEGER PRIMARY KEY)')
        connection.execute('CREATE TABLE child(parent_id INTEGER REFERENCES parent(id))')
        with self.assertRaises(sqlite3.IntegrityError):
            connection.execute('INSERT INTO child(parent_id) VALUES(42)')
        connection.close()

    def test_auth_database_initialization_uses_wal(self):
        from app import auth
        with tempfile.TemporaryDirectory() as tmp, patch.object(auth, 'AUTH_DB', Path(tmp) / 'auth.db'):
            auth.init_auth_db()
            connection = sqlite3.connect(auth.AUTH_DB)
            self.assertEqual(connection.execute('PRAGMA journal_mode').fetchone()[0].lower(), 'wal')
            connection.close()


if __name__ == '__main__':
    unittest.main()

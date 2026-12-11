import contextlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.main import _save_discovered_models


class ProviderCatalogRefreshTests(unittest.TestCase):
    def test_refresh_upserts_metadata_without_erasing_verified_tool_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'catalog.sqlite'
            with contextlib.closing(sqlite3.connect(path)) as conn, conn:
                conn.execute('''CREATE TABLE models (
                    provider_id INTEGER, model_id TEXT, display_name TEXT, categories TEXT,
                    score REAL DEFAULT 0, status TEXT, last_checked TEXT, pricing_json TEXT,
                    verified_free INTEGER, tool_calling_hint INTEGER, tool_calling_status TEXT,
                    context_length INTEGER, UNIQUE(provider_id,model_id))''')
                conn.execute("INSERT INTO models(provider_id,model_id,display_name,tool_calling_status,status) VALUES(1,'m1','Old name','verified','screened')")

            @contextlib.contextmanager
            def isolated_db():
                conn = sqlite3.connect(path)
                conn.row_factory = sqlite3.Row
                try:
                    yield conn
                    conn.commit()
                finally:
                    conn.close()

            records = [{"id": "m1", "name": "New name", "pricing": {"prompt": "0", "completion": "0"},
                        "verified_free": True, "tool_calling_hint": False, "context_length": 32000}]
            with patch('app.main.db', isolated_db):
                count = _save_discovered_models(1, records, '2026-12-10T00:00:00+00:00')
            with contextlib.closing(sqlite3.connect(path)) as conn, conn:
                row = conn.execute('SELECT display_name,status,tool_calling_status,verified_free,context_length FROM models').fetchone()
            self.assertEqual(count, 1)
            self.assertEqual(row, ('New name', 'screened', 'verified', 1, 32000))

    def test_empty_discovery_is_a_valid_refresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'catalog.sqlite'
            with contextlib.closing(sqlite3.connect(path)) as conn, conn:
                conn.execute('''CREATE TABLE models (
                    provider_id INTEGER, model_id TEXT, display_name TEXT, categories TEXT,
                    score REAL DEFAULT 0, status TEXT, last_checked TEXT, pricing_json TEXT,
                    verified_free INTEGER, tool_calling_hint INTEGER, tool_calling_status TEXT,
                    context_length INTEGER, UNIQUE(provider_id,model_id))''')
            @contextlib.contextmanager
            def isolated_db():
                conn = sqlite3.connect(path)
                conn.row_factory = sqlite3.Row
                try:
                    yield conn
                    conn.commit()
                finally:
                    conn.close()
            with patch('app.main.db', isolated_db):
                self.assertEqual(_save_discovered_models(1, []), 0)


if __name__ == '__main__':
    unittest.main()

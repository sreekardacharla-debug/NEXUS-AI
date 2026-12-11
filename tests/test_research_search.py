import os
import unittest
from unittest.mock import patch
from starlette.requests import Request

from app import main
from app.auth import current_user_id
from app.database import init_db
from app.models import ResearchSearchCreate


class FakeResponse:
    status_code = 200
    def raise_for_status(self):
        return None
    def json(self):
        return {"results": [{"title": "Example policy", "url": "https://example.org/privacy", "content": "An example privacy policy", "publishedDate": "2026-12-01", "engine": "example"}]}


class FakeAsyncClient:
    requested = None
    def __init__(self, *args, **kwargs): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *args): return False
    async def get(self, *args, **kwargs):
        FakeAsyncClient.requested = (args, kwargs)
        return FakeResponse()


class ResearchSearchTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.user_id = "research-search-test-account"
        self.token = current_user_id.set(self.user_id)
        init_db()
        main._RESEARCH_SEARCH_LAST.pop(self.user_id, None)

    def tearDown(self):
        current_user_id.reset(self.token)

    def test_endpoint_requires_https_except_localhost(self):
        with patch.dict(os.environ, {"NEXUS_SEARXNG_URL": "http://search.example.com"}):
            with self.assertRaises(Exception): main._searxng_endpoint()
        with patch.dict(os.environ, {"NEXUS_SEARXNG_URL": "http://localhost:8080"}):
            self.assertEqual(main._searxng_endpoint(), "http://localhost:8080")
        with patch.dict(os.environ, {"NEXUS_SEARXNG_URL": "https://search.example.com/"}):
            self.assertEqual(main._searxng_endpoint(), "https://search.example.com")

    def test_status_never_exposes_endpoint_credentials(self):
        with patch.dict(os.environ, {"NEXUS_SEARXNG_URL": "https://search.example.com", "NEXUS_SEARXNG_TOKEN": "test-secret-token"}):
            status = main.get_research_search_config()
        self.assertTrue(status["configured"])
        self.assertEqual(status["provider"], "SearXNG")
        self.assertNotIn("api_key", status)

    async def test_search_uses_json_and_filters_public_https_results(self):
        scope = {"type":"http", "asgi":{"version":"3.0"}, "http_version":"1.1", "method":"POST", "scheme":"http", "path":"/api/research/search", "raw_path":b"/api/research/search", "query_string":b"", "headers":[], "server":("test",80), "client":("test",1)}
        request = Request(scope)
        request.state.user = {"id": self.user_id}
        with patch.dict(os.environ, {"NEXUS_SEARXNG_URL": "https://search.example.com", "NEXUS_SEARXNG_TOKEN": "test-secret-token"}), \
             patch.object(main.httpx, "AsyncClient", FakeAsyncClient), \
             patch.object(main, "validate_public_https_url", return_value="https://example.org/privacy"):
            result = await main.search_research_web(ResearchSearchCreate(query="privacy policy", count=3, allowed_domains=["example.org"]), request)
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["provider"], "SearXNG")
        self.assertIn("SearXNG host receives", result["note"])
        args, kwargs = FakeAsyncClient.requested
        self.assertEqual(args[0], "https://search.example.com/search")
        self.assertEqual(kwargs["params"]["format"], "json")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-secret-token")
        self.assertIn("site:example.org", kwargs["params"]["q"])


if __name__ == "__main__":
    unittest.main()

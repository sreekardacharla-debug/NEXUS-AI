"""End-to-end API integration coverage using only mocked provider metadata."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx

from app import auth, main


class ProviderWorkflowIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        root = Path(self.temp_dir.name)
        self.auth_db_patch = patch.object(auth, "AUTH_DB", root / "auth.sqlite")
        self.data_dir_patch = patch.object(auth, "DATA_DIR", root / "data")
        self.auth_db_patch.start()
        self.data_dir_patch.start()
        self.registration_patch = patch.object(auth, "REGISTRATION_ENABLED", True)
        self.registration_patch.start()
        self.paid_patch = patch.dict(os.environ, {"NEXUS_ALLOW_PAID_MODELS": "false"})
        self.paid_patch.start()
        auth.init_auth_db()

        self.transport = httpx.ASGITransport(app=main.app)
        self.client = httpx.AsyncClient(transport=self.transport, base_url="http://testserver")
        self.second_client = httpx.AsyncClient(transport=self.transport, base_url="http://testserver")

    async def asyncTearDown(self):
        await self.client.aclose()
        await self.second_client.aclose()
        self.paid_patch.stop()
        self.registration_patch.stop()
        self.data_dir_patch.stop()
        self.auth_db_patch.stop()
        self.temp_dir.cleanup()

    async def _register_and_login(self, client, email):
        password = "integration-test-password-2026"
        response = await client.post("/api/auth/register", json={"email": email, "password": password})
        self.assertEqual(response.status_code, 200, response.text)
        response = await client.post("/api/auth/login", json={"email": email, "password": password})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["account"]["id"]

    async def test_authenticated_provider_discovery_health_and_free_first_routing(self):
        first_user = await self._register_and_login(self.client, "first@example.test")
        self.assertTrue(first_user)

        unauthenticated = await self.second_client.get("/api/providers/health")
        self.assertEqual(unauthenticated.status_code, 401)

        created = await self.client.post("/api/providers", json={
            "name": "Integration Mock",
            "base_url": "https://api.example.test/v1",
            "api_key": "integration-secret-do-not-leak",
        })
        self.assertEqual(created.status_code, 200, created.text)
        provider_id = created.json()["id"]
        self.assertNotIn("integration-secret-do-not-leak", created.text)

        metadata = [
            {"id": "org/free-integration-test", "name": "Free Integration Model",
             "pricing": {"prompt": "0", "completion": "0"}, "verified_free": True,
             "tool_calling_hint": False},
            {"id": "org/unknown-price-integration-test", "name": "Unknown Price Model",
             "pricing": {}, "verified_free": False, "tool_calling_hint": False},
        ]
        with patch("app.main.discover_model_records", new=AsyncMock(return_value=metadata)) as discover_call, \
             patch("app.main._sync_specialist_agents", return_value={"created": 0, "updated": 0, "active_or_standby": 0}):
            discovered = await self.client.post(f"/api/providers/{provider_id}/discover")
        self.assertEqual(discovered.status_code, 200, discovered.text)
        self.assertEqual(discovered.json()["discovered"], 2)
        discover_call.assert_awaited_once()

        health = await self.client.get("/api/providers/health")
        self.assertEqual(health.status_code, 200, health.text)
        health_body = health.json()
        self.assertEqual(health_body["network_requests_made"], 0)
        self.assertEqual(health_body["check_type"], "configuration_only")
        self.assertEqual(len(health_body["providers"]), 1)
        self.assertEqual(health_body["providers"][0]["model_count"], 2)
        self.assertTrue(health_body["providers"][0]["credential_configured"])
        self.assertNotIn("integration-secret-do-not-leak", health.text)

        routing = await self.client.get("/api/models/routing?category=Reasoning")
        self.assertEqual(routing.status_code, 200, routing.text)
        routing_body = routing.json()
        self.assertEqual(routing_body["provider_calls_made"], 0)
        self.assertFalse(routing_body["paid_models_allowed"])
        self.assertEqual([item["model_id"] for item in routing_body["candidates"]],
                         ["org/free-integration-test"])
        self.assertTrue(routing_body["candidates"][0]["free_eligible"])

        overview = await self.client.get("/api/overview")
        self.assertEqual(overview.status_code, 200, overview.text)
        self.assertEqual(len(overview.json()["providers"]), 1)
        self.assertEqual(len(overview.json()["models"]), 2)
        self.assertNotIn("integration-secret-do-not-leak", overview.text)

        # A second signed-in account receives a separate database and sees no first-user data.
        await self._register_and_login(self.second_client, "second@example.test")
        second_health = await self.second_client.get("/api/providers/health")
        self.assertEqual(second_health.status_code, 200, second_health.text)
        self.assertEqual(second_health.json()["providers"], [])
        second_overview = await self.second_client.get("/api/overview")
        self.assertEqual(second_overview.status_code, 200, second_overview.text)
        self.assertEqual(second_overview.json()["providers"], [])
        self.assertEqual(second_overview.json()["models"], [])

    async def test_discovery_failure_never_echoes_provider_error_details(self):
        await self._register_and_login(self.client, "failure@example.test")
        created = await self.client.post("/api/providers", json={
            "name": "Failing Mock",
            "base_url": "https://api.example.test/v1",
            "api_key": "failure-secret-must-not-appear",
        })
        self.assertEqual(created.status_code, 200, created.text)
        provider_id = created.json()["id"]
        with patch("app.main.discover_model_records",
                   new=AsyncMock(side_effect=RuntimeError("upstream echoed failure-secret-must-not-appear"))):
            response = await self.client.post(f"/api/providers/{provider_id}/discover")
        self.assertEqual(response.status_code, 502)
        self.assertIn("RuntimeError", response.text)
        self.assertNotIn("upstream echoed", response.text)
        self.assertNotIn("failure-secret-must-not-appear", response.text)


if __name__ == "__main__":
    unittest.main()

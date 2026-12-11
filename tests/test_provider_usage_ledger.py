import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, AsyncMock

from app.auth import current_user_id
from app.database import db, init_db
from app import main
from app.providers import UsageText


class ProviderUsageLedgerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.token = current_user_id.set("usage-test-account")
        self.data_patch = patch("app.auth.DATA_DIR", Path(self.temp.name))
        self.data_patch.start()
        init_db()
        with db() as c:
            c.execute("INSERT INTO providers(name,base_url,api_key) VALUES(?,?,?)",
                      ("Mock Provider", "https://provider.test/v1", "encrypted-secret"))

    def tearDown(self):
        current_user_id.reset(self.token)
        self.data_patch.stop()
        self.temp.cleanup()

    def _events(self):
        with db() as c:
            return [dict(row) for row in c.execute("SELECT * FROM provider_usage_events ORDER BY rowid")]

    async def test_completion_wrapper_records_provider_reported_usage(self):
        with patch("app.main._provider_chat_completion", new=AsyncMock(
                return_value=UsageText("answer", {
                    "prompt_tokens": 20, "completion_tokens": 7, "total_tokens": 27,
                    "total_tokens_derived": False, "reported_cost": 0.001,
                    "cost_currency": "USD"
                }))):
            result = await main.chat_completion("https://provider.test/v1", "encrypted-secret", "free-model", "hi")
        self.assertEqual(result, "answer")
        event = self._events()[0]
        self.assertEqual(event["provider_name"], "Mock Provider")
        self.assertEqual(event["total_tokens"], 27)
        self.assertEqual(event["reported_cost"], 0.001)
        self.assertEqual(event["usage_source"], "provider_reported")

    async def test_failed_request_records_unknown_usage_and_safe_error_type(self):
        with patch("app.main._provider_chat_completion", new=AsyncMock(
                side_effect=RuntimeError("raw upstream payload contains a secret"))):
            with self.assertRaises(RuntimeError):
                await main.chat_completion("https://provider.test/v1", "encrypted-secret", "model-x", "hello")
        event = self._events()[0]
        self.assertEqual(event["status"], "failed")
        self.assertIsNone(event["total_tokens"])
        self.assertIsNone(event["reported_cost"])
        self.assertEqual(event["error_type"], "RuntimeError")
        self.assertNotIn("raw upstream", str(event))
        self.assertNotIn("encrypted-secret", str(event))

    def test_summary_and_event_list_keep_missing_usage_unknown(self):
        main._record_provider_usage_event("https://provider.test/v1", "encrypted-secret", "model-a",
                                          "chat_completion", "succeeded", None, 14)
        main._record_provider_usage_event("https://provider.test/v1", "encrypted-secret", "model-b",
                                          "chat_completion", "succeeded", {
                                              "prompt_tokens": 10, "completion_tokens": 5,
                                              "total_tokens": 15, "total_tokens_derived": False,
                                              "reported_cost": None, "cost_currency": None
                                          }, 18)
        summary = main.provider_usage_summary(30)
        self.assertEqual(summary["totals"]["requests"], 2)
        self.assertEqual(summary["totals"]["unknown_token_events"], 1)
        self.assertEqual(summary["totals"]["unknown_cost_events"], 2)
        self.assertEqual(summary["totals"]["total_tokens"], 15)
        self.assertEqual(summary["reported_costs"], [])
        events = main.provider_usage_events(10)["events"]
        self.assertEqual(len(events), 2)
        self.assertIsNone(events[1]["total_tokens"])

    def test_usage_isolated_between_accounts(self):
        main._record_provider_usage_event("https://provider.test/v1", "encrypted-secret", "model-a",
                                          "chat_completion", "succeeded", None, 5)
        other = current_user_id.set("different-account")
        try:
            init_db()
            self.assertEqual(main.provider_usage_events(10)["events"], [])
        finally:
            current_user_id.reset(other)

    def test_usage_reporting_failure_does_not_escape(self):
        with patch("app.main.db", side_effect=RuntimeError("db failure")):
            main._record_provider_usage_event("https://provider.test/v1", "encrypted-secret", "model",
                                              "chat_completion", "succeeded", None, 1)

    def test_usage_window_limits_are_enforced(self):
        with self.assertRaises(Exception):
            main.provider_usage_summary(366)
        with self.assertRaises(Exception):
            main.provider_usage_events(201)

class ProviderUsageLimitTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.token = current_user_id.set("usage-limit-account")
        self.data_patch = patch("app.auth.DATA_DIR", Path(self.temp.name))
        self.data_patch.start()
        init_db()
        with db() as c:
            self.provider_id = c.execute(
                "INSERT INTO providers(name,base_url,api_key) VALUES(?,?,?)",
                ("Limited Provider", "https://limited.test/v1", "encrypted-limited")
            ).lastrowid

    def tearDown(self):
        current_user_id.reset(self.token)
        self.data_patch.stop()
        self.temp.cleanup()

    def _set_limit(self, limit):
        from app.models import ProviderUsagePolicyUpdate
        return main.update_provider_usage_policy(self.provider_id,
                                                 ProviderUsagePolicyUpdate(daily_request_limit=limit))

    async def test_limit_blocks_before_provider_call_and_records_block(self):
        self._set_limit(1)
        provider_response = UsageText("ok", None)
        with patch("app.main._provider_chat_completion", new=AsyncMock(return_value=provider_response)) as call:
            self.assertEqual(await main.chat_completion("https://limited.test/v1", "encrypted-limited", "m", "a"), "ok")
            with self.assertRaises(main.ProviderRequestLimitError):
                await main.chat_completion("https://limited.test/v1", "encrypted-limited", "m", "b")
        self.assertEqual(call.await_count, 1)
        with db() as c:
            rows = [dict(x) for x in c.execute("SELECT status,error_type FROM provider_usage_events ORDER BY rowid")]
        self.assertEqual([x["status"] for x in rows], ["succeeded", "blocked"])
        self.assertEqual(rows[1]["error_type"], "DailyRequestLimitExceeded")
        summary = main.provider_usage_summary(30)["totals"]
        self.assertEqual(summary["requests"], 1)
        self.assertEqual(summary["blocked"], 1)

    async def test_failed_generation_also_consumes_one_reserved_slot(self):
        self._set_limit(1)
        with patch("app.main._provider_chat_completion", new=AsyncMock(side_effect=RuntimeError("provider down"))) as call:
            with self.assertRaisesRegex(RuntimeError, "provider down"):
                await main.chat_completion("https://limited.test/v1", "encrypted-limited", "m", "a")
            with self.assertRaises(main.ProviderRequestLimitError):
                await main.chat_completion("https://limited.test/v1", "encrypted-limited", "m", "b")
        self.assertEqual(call.await_count, 1)
        with db() as c:
            self.assertEqual(c.execute("SELECT status FROM provider_usage_events ORDER BY rowid").fetchall()[0][0], "failed")

    async def test_concurrent_calls_cannot_both_pass_same_limit(self):
        import asyncio
        self._set_limit(1)
        async def slow_result(*args):
            await asyncio.sleep(0.02)
            return UsageText("done", None)
        with patch("app.main._provider_chat_completion", new=AsyncMock(side_effect=slow_result)) as call:
            results = await asyncio.gather(
                main.chat_completion("https://limited.test/v1", "encrypted-limited", "m", "a"),
                main.chat_completion("https://limited.test/v1", "encrypted-limited", "m", "b"),
                return_exceptions=True,
            )
        self.assertEqual(call.await_count, 1)
        self.assertEqual(sum(isinstance(x, main.ProviderRequestLimitError) for x in results), 1)

    def test_policy_api_lists_usage_and_validates_limit_range(self):
        self._set_limit(5)
        data = main.list_provider_usage_policies()
        policy = data["policies"][0]
        self.assertEqual(policy["daily_request_limit"], 5)
        self.assertEqual(policy["daily_requests_used"], 0)
        from app.models import ProviderUsagePolicyUpdate
        from pydantic import ValidationError
        with self.assertRaises(ValidationError):
            ProviderUsagePolicyUpdate(daily_request_limit=10001)

    async def test_policy_database_failure_stops_before_provider_contact(self):
        with patch("app.main.db", side_effect=RuntimeError("ledger unavailable")), \
             patch("app.main._provider_chat_completion", new=AsyncMock(return_value=UsageText("unsafe", None))) as call:
            with self.assertRaisesRegex(RuntimeError, "no provider request was sent"):
                await main.chat_completion("https://limited.test/v1", "encrypted-limited", "m", "prompt")
        call.assert_not_awaited()

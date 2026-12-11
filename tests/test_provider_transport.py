import unittest
from unittest.mock import AsyncMock, patch
import httpx
from app.providers import _is_zero_price, discover_model_records, chat_completion, probe_tool_calling

class ProviderMetadataTests(unittest.IsolatedAsyncioTestCase):
    async def test_discovery_keeps_explicit_zero_pricing_and_tool_hint(self):
        payload = {"data": [
            {"id": "org/free-model", "pricing": {"prompt": "0", "completion": "0"}, "supported_parameters": ["tools"]},
            {"id": "org/unknown", "pricing": {"prompt": "0"}},
        ]}
        with patch("app.providers._headers", return_value={"Authorization": "Bearer test"}), patch("app.providers._request", new=AsyncMock(return_value=payload)):
            records = await discover_model_records("https://example.test/v1", "encrypted")
        self.assertTrue(records[0]["verified_free"])
        self.assertTrue(records[0]["tool_calling_hint"])
        self.assertFalse(records[1]["verified_free"])

    async def test_chat_completion_rejects_malformed_response(self):
        with patch("app.providers._headers", return_value={"Authorization": "Bearer test"}), patch("app.providers._request", new=AsyncMock(return_value={"choices": []})):
            with self.assertRaisesRegex(RuntimeError, "valid chat completion"):
                await chat_completion("https://example.test/v1", "encrypted", "m", "hello")

    async def test_tool_probe_requires_the_expected_function_and_arguments(self):
        payload = {"choices": [{"message": {"tool_calls": [{"type": "function", "function": {
            "name": "nexus_capability_probe", "arguments": '{"status":"ok"}'
        }}]}}]}
        with patch("app.providers._headers", return_value={"Authorization": "Bearer test"}), patch("app.providers._request", new=AsyncMock(return_value=payload)) as request:
            result = await probe_tool_calling("https://example.test/v1", "encrypted", "m")
        self.assertTrue(result["supported"])
        self.assertEqual(request.await_args.kwargs["json"]["tool_choice"]["function"]["name"], "nexus_capability_probe")

    async def test_tool_probe_does_not_treat_normal_text_as_support(self):
        payload = {"choices": [{"message": {"content": "I can use tools."}}]}
        with patch("app.providers._headers", return_value={"Authorization": "Bearer test"}), patch("app.providers._request", new=AsyncMock(return_value=payload)):
            result = await probe_tool_calling("https://example.test/v1", "encrypted", "m")
        self.assertFalse(result["supported"])

    def test_zero_price_requires_numeric_zero(self):
        self.assertTrue(_is_zero_price("0"))
        self.assertFalse(_is_zero_price(None))
        self.assertFalse(_is_zero_price("unknown"))

if __name__ == "__main__":
    unittest.main()

class NativeToolTransportTests(unittest.IsolatedAsyncioTestCase):
    async def test_tool_chat_sends_allowlisted_schema_and_preserves_calls(self):
        from app.providers import chat_completion_with_tools
        expected = {"role": "assistant", "tool_calls": [{"id": "c1", "type": "function",
                    "function": {"name": "workspace_list", "arguments": '{"path":"."}'}}]}
        with patch("app.providers._headers", return_value={"Authorization": "Bearer test"}), \
             patch("app.providers._request", new=AsyncMock(return_value={"choices": [{"message": expected}]})) as request:
            message = await chat_completion_with_tools("https://example.test/v1", "encrypted", "m",
                                                        [{"role": "user", "content": "list files"}],
                                                        [{"type": "function", "function": {"name": "workspace_list"}}])
        self.assertEqual(message, expected)
        self.assertEqual(request.await_args.kwargs["json"]["tool_choice"], "auto")
        self.assertEqual(request.await_args.kwargs["json"]["tools"][0]["function"]["name"], "workspace_list")

class ProviderUsageNormalizationTests(unittest.TestCase):
    def test_normalizes_provider_tokens_and_explicit_cost_only(self):
        from app.providers import extract_provider_usage
        usage = extract_provider_usage({"usage": {
            "prompt_tokens": 120, "completion_tokens": 30, "total_tokens": 150,
            "cost": 0.0042, "currency": "usd"
        }})
        self.assertEqual(usage["prompt_tokens"], 120)
        self.assertEqual(usage["completion_tokens"], 30)
        self.assertEqual(usage["total_tokens"], 150)
        self.assertFalse(usage["total_tokens_derived"])
        self.assertEqual(usage["reported_cost"], 0.0042)
        self.assertEqual(usage["cost_currency"], "USD")

    def test_maps_input_output_token_fields_and_marks_derived_total(self):
        from app.providers import extract_provider_usage
        usage = extract_provider_usage({"usage": {"input_tokens": "11", "output_tokens": 9}})
        self.assertEqual(usage["prompt_tokens"], 11)
        self.assertEqual(usage["completion_tokens"], 9)
        self.assertEqual(usage["total_tokens"], 20)
        self.assertTrue(usage["total_tokens_derived"])
        self.assertIsNone(usage["reported_cost"])

    def test_missing_and_malformed_usage_stays_unknown(self):
        from app.providers import extract_provider_usage
        self.assertIsNone(extract_provider_usage({"choices": []}))
        self.assertIsNone(extract_provider_usage({"usage": {"prompt_tokens": -1, "completion_tokens": True}}))
        self.assertIsNone(extract_provider_usage({"usage": {"prompt_tokens": 2.5}}))

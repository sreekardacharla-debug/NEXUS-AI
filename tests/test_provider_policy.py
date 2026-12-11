import os
import unittest
from unittest.mock import patch
from app.provider_policy import is_explicitly_free, routing_order

class ProviderPolicyTests(unittest.TestCase):
    def test_openrouter_free_suffix_is_explicitly_free(self):
        self.assertTrue(is_explicitly_free("OpenRouter", "meta-llama/model:free"))

    def test_free_tier_provider_does_not_make_every_model_free(self):
        self.assertFalse(is_explicitly_free("Groq", "llama-3.3-70b-versatile"))

    def test_user_named_free_provider_does_not_bypass_model_marker(self):
        self.assertFalse(is_explicitly_free("FreeOpenLLM / FreeLLMAPI", "model-without-pricing-marker"))

    def test_free_models_rank_before_unknown_models(self):
        models = [
            {"provider_id": 1, "provider_name": "Groq", "model_id": "paid-ish", "categories": ["Coding"], "score": 99},
            {"provider_id": 2, "provider_name": "OpenRouter", "model_id": "qwen:free", "categories": ["Coding"], "score": 60},
        ]
        with patch.dict(os.environ, {"NEXUS_ALLOW_PAID_MODELS": "false"}):
            result = routing_order(models, "Coding", {})
        self.assertEqual([m["model_id"] for m in result], ["qwen:free"])

    def test_provider_reported_zero_pricing_is_free_in_routing(self):
        model = {"provider_id": 3, "provider_name": "Groq", "model_id": "llama-hosted",
                 "categories": ["Coding"], "score": 5,
                 "pricing_json": '{"prompt":"0","completion":"0"}', "verified_free": False}
        with patch.dict(os.environ, {"NEXUS_ALLOW_PAID_MODELS": "false"}):
            self.assertEqual([x["model_id"] for x in routing_order([model], "Coding", {})], ["llama-hosted"])

    def test_unknown_pricing_is_not_promoted_to_free(self):
        model = {"provider_id": 3, "provider_name": "Groq", "model_id": "llama-hosted",
                 "categories": ["Coding"], "score": 99, "pricing_json": '{}', "verified_free": False}
        with patch.dict(os.environ, {"NEXUS_ALLOW_PAID_MODELS": "false"}):
            self.assertEqual(routing_order([model], "Coding", {}), [])

    def test_paid_candidates_require_explicit_opt_in(self):
        model = {"provider_id": 1, "provider_name": "Groq", "model_id": "model-x", "categories": ["Coding"], "score": 10}
        with patch.dict(os.environ, {"NEXUS_ALLOW_PAID_MODELS": "true"}):
            self.assertEqual(len(routing_order([model], "Coding", {})), 1)

    def test_runtime_reliability_can_break_a_near_tie(self):
        models = [
            {"provider_id": 1, "provider_name": "OpenRouter", "model_id": "model-a:free",
             "categories": ["Coding"], "score": 50},
            {"provider_id": 2, "provider_name": "OpenRouter", "model_id": "model-b:free",
             "categories": ["Coding"], "score": 50, "success_count": 9, "failure_count": 1,
             "avg_latency_ms": 500},
        ]
        with patch.dict(os.environ, {"NEXUS_ALLOW_PAID_MODELS": "false"}):
            result = routing_order(models, "Coding", {})
        self.assertEqual(result[0]["model_id"], "model-b:free")
        self.assertEqual(result[0]["runtime_reliability"], 0.9)

    def test_cooldown_moves_model_behind_healthy_fallback(self):
        models = [
            {"provider_id": 1, "provider_name": "OpenRouter", "model_id": "cooling:free",
             "categories": ["Coding"], "score": 100, "cooldown_until": 9_999_999_999},
            {"provider_id": 2, "provider_name": "OpenRouter", "model_id": "healthy:free",
             "categories": ["Coding"], "score": 20},
        ]
        with patch.dict(os.environ, {"NEXUS_ALLOW_PAID_MODELS": "false"}):
            result = routing_order(models, "Coding", {})
        self.assertEqual([x["model_id"] for x in result], ["healthy:free", "cooling:free"])
        self.assertTrue(result[1]["cooldown_active"])

    def test_free_policy_precedes_runtime_quality(self):
        models = [
            {"provider_id": 1, "provider_name": "OpenRouter", "model_id": "free:free",
             "categories": ["Coding"], "score": 1},
            {"provider_id": 2, "provider_name": "Groq", "model_id": "paid-model",
             "categories": ["Coding"], "score": 99, "success_count": 100},
        ]
        with patch.dict(os.environ, {"NEXUS_ALLOW_PAID_MODELS": "true"}):
            result = routing_order(models, "Coding", {})
        self.assertEqual([x["model_id"] for x in result], ["free:free", "paid-model"])

if __name__ == "__main__": unittest.main()

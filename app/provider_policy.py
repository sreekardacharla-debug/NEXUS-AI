"""Provider catalogue and conservative free-tier model routing policy."""
from __future__ import annotations

import os
import time
from urllib.parse import urlparse

PROVIDER_CATALOG = [
    {"id": "openrouter", "name": "OpenRouter", "base_url": "https://openrouter.ai/api/v1", "key_required": True, "notes": "Discover models; free variants are commonly marked with :free. Availability and limits change."},
    {"id": "groq", "name": "Groq", "base_url": "https://api.groq.com/openai/v1", "key_required": True, "notes": "Some models may have free-tier quotas; check current provider terms."},
    {"id": "nvidia_nim", "name": "NVIDIA NIM", "base_url": "https://integrate.api.nvidia.com/v1", "key_required": True, "notes": "Model access and credits depend on the account and model."},
    {"id": "huggingface", "name": "Hugging Face Inference Providers", "base_url": "https://router.huggingface.co/v1", "key_required": True, "notes": "Usage depends on provider credits and account limits."},
    {"id": "together", "name": "Together AI", "base_url": "https://api.together.xyz/v1", "key_required": True, "notes": "Check current credits and pricing before use."},
    {"id": "freeopenllm", "name": "FreeOpenLLM / FreeLLMAPI", "base_url": "", "key_required": True, "notes": "Compatible endpoint preset. A provider name alone does not prove zero cost; only models explicitly marked free are routed by default."},
    {"id": "custom", "name": "Custom OpenAI-compatible provider", "base_url": "", "key_required": True, "notes": "Use for other compatible free/open-model hosts or self-hosted endpoints."},
]


def is_explicitly_free(provider_name: str, model_id: str, pricing: dict | None = None, verified_free: bool = False) -> bool:
    p = (provider_name or "").lower()
    m = (model_id or "").lower()
    if verified_free:
        return True
    if m.endswith(":free") or "free" in m.split("/")[-1]:
        return True
    # Provider metadata is stronger than naming: require both input and output
    # prices to be explicitly present and exactly zero. Missing means unknown.
    if isinstance(pricing, dict) and "prompt" in pricing and "completion" in pricing:
        try:
            return float(pricing["prompt"]) == 0.0 and float(pricing["completion"]) == 0.0
        except (TypeError, ValueError):
            return False
    # Provider display names are user-editable and cannot establish zero-cost access.
    # FreeOpenLLM/FreeLLMAPI endpoints are supported, but their model IDs must still
    # carry a free marker until a provider supplies verifiable per-model pricing metadata.
    return False


def paid_models_allowed() -> bool:
    return os.getenv("NEXUS_ALLOW_PAID_MODELS", "false").strip().lower() in {"1", "true", "yes"}


def routing_order(models, category: str, measured_order: dict):
    """Rank eligible candidates using category quality and observed runtime health.

    Free/explicitly-zero-priced models always precede paid models. A cooldown does
    not permanently remove a candidate: it moves it behind healthy fallbacks.
    Runtime signals are advisory and never override the free-only policy.
    """
    eligible = []
    now = time.time()
    for original in models:
        model = dict(original)
        cats = model.get("categories", [])
        key = (model["provider_id"], model["model_id"])
        if category != "Reasoning" and category not in cats and key not in measured_order:
            continue
        pricing = model.get("pricing", model.get("pricing_json"))
        if isinstance(pricing, str):
            import json
            try:
                pricing = json.loads(pricing)
            except (TypeError, ValueError):
                pricing = None
        verified = bool(model.get("verified_free", False))
        free = is_explicitly_free(model.get("provider_name", ""), model["model_id"], pricing, verified)
        if not free and not paid_models_allowed():
            continue

        category_score = float(measured_order.get(key, model.get("score", 0)) or 0)
        successes = max(0, int(model.get("success_count", 0) or 0))
        failures = max(0, int(model.get("failure_count", 0) or 0))
        attempts = successes + failures
        reliability = (successes / attempts) if attempts else 0.5
        latency = max(0, float(model.get("avg_latency_ms", 0) or 0))
        # Small adjustments only: category evidence remains the dominant signal.
        reliability_adjustment = (reliability - 0.5) * 12 if attempts else 0
        latency_penalty = min(5.0, latency / 5000.0) if latency else 0
        routing_score = category_score + reliability_adjustment - latency_penalty
        cooldown_until = float(model.get("cooldown_until", 0) or 0)
        cooldown_active = cooldown_until > now
        model.update({
            "routing_score": round(routing_score, 2),
            "runtime_reliability": round(reliability, 3) if attempts else None,
            "cooldown_active": cooldown_active,
            "free_eligible": free,
        })
        eligible.append((0 if free else 1, 1 if cooldown_active else 0,
                         -routing_score, latency if latency else float("inf"),
                         model["model_id"], model))
    eligible.sort(key=lambda x: x[:-1])
    return [item[-1] for item in eligible]


def validate_provider_endpoint(base_url: str) -> dict:
    """Validate an OpenAI-compatible base URL without making a network request."""
    value = (base_url or "").strip()
    parsed = urlparse(value)
    if parsed.scheme not in {"https", "http"} or not parsed.hostname:
        raise ValueError("Provider URL must be an absolute HTTP(S) URL.")
    local_hosts = {"localhost", "127.0.0.1", "::1"}
    if parsed.scheme != "https" and parsed.hostname not in local_hosts:
        raise ValueError("Remote provider endpoints must use HTTPS.")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Provider URL must not contain credentials, query parameters, or fragments.")
    if any(part in {".", ".."} for part in parsed.path.split("/")):
        raise ValueError("Provider URL contains an invalid path segment.")
    normalized = value.rstrip("/")
    return {
        "base_url": normalized,
        "api_style": "openai-compatible",
        "models_path": normalized + "/models",
        "chat_completions_path": normalized + "/chat/completions",
        "transport_security": "local-http" if parsed.scheme == "http" else "https",
        "host": parsed.hostname,
    }


def provider_configuration_status(provider: dict, model_count: int = 0, last_checked: str | None = None) -> dict:
    """Describe saved provider readiness; this is configuration-only, not a live health probe."""
    try:
        endpoint = validate_provider_endpoint(str(provider.get("base_url") or ""))
        endpoint_valid = True
        error = None
    except ValueError as exc:
        endpoint = {"api_style": "unknown", "models_path": None, "chat_completions_path": None,
                    "transport_security": "unknown", "host": None}
        endpoint_valid = False
        error = str(exc)
    enabled = bool(provider.get("enabled", 1))
    credential_present = bool(provider.get("api_key"))
    if not enabled:
        status = "disabled"
    elif not endpoint_valid:
        status = "invalid_configuration"
    elif not credential_present:
        status = "missing_credential"
    elif model_count:
        status = "catalogued"
    else:
        status = "configured"
    return {
        "id": provider.get("id"), "name": provider.get("name"), "enabled": enabled,
        "status": status, "endpoint_valid": endpoint_valid,
        "credential_configured": credential_present, "api_style": endpoint["api_style"],
        "transport_security": endpoint["transport_security"], "host": endpoint["host"],
        "model_count": int(model_count), "last_discovery_at": last_checked,
        "error": error, "live_connectivity_checked": False,
    }

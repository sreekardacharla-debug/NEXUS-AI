"""OpenAI-compatible provider transport with bounded retries and safe errors."""
from __future__ import annotations

import asyncio
import json
import math
import random
from typing import Any
from urllib.parse import urlparse

import httpx
from .config import decrypt_secret

RETRYABLE_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}


class UsageText(str):
    """String-compatible completion result carrying optional provider usage metadata."""
    def __new__(cls, content: str, usage: dict[str, Any] | None = None):
        value = super().__new__(cls, content)
        value.usage = usage or None
        return value


class UsageDict(dict):
    """Dictionary-compatible response carrying metadata outside its serialized keys."""
    def __init__(self, value: dict[str, Any], usage: dict[str, Any] | None = None):
        super().__init__(value)
        self.usage = usage or None


def _safe_usage_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, float):
        return int(value) if math.isfinite(value) and value >= 0 and value.is_integer() else None
    if isinstance(value, str) and value.strip().isdigit():
        try:
            return int(value.strip())
        except (ValueError, OverflowError):
            return None
    return None


def _safe_usage_cost(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) and result >= 0 else None


def extract_provider_usage(payload: Any) -> dict[str, Any] | None:
    """Normalize only usage values present in the provider's response; never estimate spend."""
    if not isinstance(payload, dict) or not isinstance(payload.get("usage"), dict):
        return None
    raw = payload["usage"]
    prompt = _safe_usage_int(raw.get("prompt_tokens", raw.get("input_tokens")))
    completion = _safe_usage_int(raw.get("completion_tokens", raw.get("output_tokens")))
    total = _safe_usage_int(raw.get("total_tokens"))
    derived = False
    if total is None and prompt is not None and completion is not None:
        total = prompt + completion
        derived = True
    cost = _safe_usage_cost(raw.get("cost", raw.get("total_cost")))
    currency_value = raw.get("currency", raw.get("cost_currency"))
    currency = None
    if isinstance(currency_value, str):
        candidate_currency = currency_value.strip().upper()
        if 3 <= len(candidate_currency) <= 8 and candidate_currency.isalnum():
            currency = candidate_currency
    if all(value is None for value in (prompt, completion, total, cost)):
        return None
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": total,
        "total_tokens_derived": derived,
        "reported_cost": cost,
        "cost_currency": currency,
    }


def _headers(encrypted_key: str) -> dict[str, str]:
    key = decrypt_secret(encrypted_key)
    if not key or "\n" in key or "\r" in key:
        raise ValueError("Provider credential is invalid")
    return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}


def _safe_error(response: httpx.Response) -> RuntimeError:
    # Do not echo provider response bodies: they can contain request data or secrets.
    return RuntimeError(f"Provider request failed with HTTP {response.status_code}")


async def _request(method: str, url: str, *, headers: dict[str, str], json: dict | None = None):
    parsed = urlparse(url)
    if parsed.scheme != "https" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("Remote provider endpoints must use HTTPS")
    timeout = httpx.Timeout(connect=10, read=90, write=30, pool=10)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        for attempt in range(3):
            try:
                response = await client.request(method, url, headers=headers, json=json)
            except (httpx.TimeoutException, httpx.NetworkError):
                if attempt == 2:
                    raise RuntimeError("Provider connection failed after bounded retries")
                await asyncio.sleep((0.5 * (2 ** attempt)) + random.random() * 0.15)
                continue
            if response.status_code in RETRYABLE_STATUS and attempt < 2:
                retry_after = response.headers.get("retry-after", "")
                try:
                    delay = min(4.0, max(0.25, float(retry_after)))
                except ValueError:
                    delay = (0.5 * (2 ** attempt)) + random.random() * 0.15
                await asyncio.sleep(delay)
                continue
            if response.is_error:
                raise _safe_error(response)
            try:
                return response.json()
            except ValueError as exc:
                raise RuntimeError("Provider returned invalid JSON") from exc
    raise RuntimeError("Provider request failed")


async def discover_model_records(base_url: str, encrypted_key: str) -> list[dict[str, Any]]:
    """Return model IDs plus provider-supplied pricing/capability metadata when available."""
    payload = await _request("GET", base_url.rstrip("/") + "/models", headers=_headers(encrypted_key))
    data = payload.get("data", payload.get("models", [])) if isinstance(payload, dict) else []
    records = []
    for item in data if isinstance(data, list) else []:
        if not isinstance(item, dict):
            continue
        model_id = item.get("id") or item.get("name")
        if not model_id:
            continue
        pricing = item.get("pricing") if isinstance(item.get("pricing"), dict) else {}
        # OpenRouter publishes per-token prices as strings. Zero is accepted only
        # when both prompt and completion prices are explicitly present and zero.
        zero_priced = (
            "prompt" in pricing and "completion" in pricing
            and _is_zero_price(pricing.get("prompt"))
            and _is_zero_price(pricing.get("completion"))
        )
        records.append({
            "id": str(model_id),
            "name": str(item.get("name") or model_id),
            "pricing": pricing,
            "verified_free": bool(zero_priced),
            "tool_calling_hint": "tools" in (item.get("supported_parameters") or []),
            "context_length": item.get("context_length"),
        })
    return records


def _is_zero_price(value: Any) -> bool:
    try:
        return float(value) == 0.0
    except (TypeError, ValueError):
        return False


async def discover_models(base_url: str, encrypted_key: str):
    return [record["id"] for record in await discover_model_records(base_url, encrypted_key)]


async def chat_completion(base_url: str, encrypted_key: str, model: str, prompt: str):
    url = base_url.rstrip("/") + "/chat/completions"
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are a helpful specialist inside NEXUS AI. Be accurate, concise, and state limitations."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.4,
    }
    data = await _request("POST", url, headers=_headers(encrypted_key), json=body)
    try:
        content = data["choices"][0]["message"].get("content")
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("Provider response did not contain a valid chat completion") from exc
    if isinstance(content, list):
        content = "\n".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("Provider returned an empty or unsupported response")
    return UsageText(content.strip(), extract_provider_usage(data))


async def probe_tool_calling(base_url: str, encrypted_key: str, model: str) -> dict[str, Any]:
    """Verify native function calling with a harmless, forced no-op function call.

    This is a live model request. It verifies the response protocol only; it does
    not grant the model access to any real NEXUS tool or execute the returned call.
    """
    url = base_url.rstrip("/") + "/chat/completions"
    function_name = "nexus_capability_probe"
    body = {
        "model": model,
        "messages": [{
            "role": "user",
            "content": 'Call the nexus_capability_probe function exactly once with {"status":"ok"}. Do not answer in normal text.',
        }],
        "tools": [{
            "type": "function",
            "function": {
                "name": function_name,
                "description": "A harmless no-op used only to verify native tool-call response support.",
                "parameters": {
                    "type": "object",
                    "properties": {"status": {"type": "string", "enum": ["ok"]}},
                    "required": ["status"],
                    "additionalProperties": False,
                },
            },
        }],
        "tool_choice": {"type": "function", "function": {"name": function_name}},
        "temperature": 0,
    }
    data = await _request("POST", url, headers=_headers(encrypted_key), json=body)
    try:
        message = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("Provider response did not contain a valid capability-probe completion") from exc
    calls = message.get("tool_calls") if isinstance(message, dict) else None
    if not isinstance(calls, list):
        return UsageDict({"supported": False, "reason": "The model returned a normal response instead of a tool call."},
                         extract_provider_usage(data))
    for call in calls:
        if not isinstance(call, dict):
            continue
        function = call.get("function") if isinstance(call.get("function"), dict) else {}
        if function.get("name") != function_name:
            continue
        arguments = function.get("arguments")
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except ValueError:
                continue
        if isinstance(arguments, dict) and arguments.get("status") == "ok":
            return UsageDict({"supported": True, "reason": "The model returned the expected native tool-call structure."},
                             extract_provider_usage(data))
    return UsageDict({"supported": False, "reason": "The model did not return the expected function name and arguments."},
                     extract_provider_usage(data))


async def chat_completion_with_tools(base_url: str, encrypted_key: str, model: str,
                                    messages: list[dict[str, Any]], tools: list[dict[str, Any]]):
    """Return a provider assistant message with native tool calls preserved."""
    body = {"model": model, "messages": messages, "tools": tools, "tool_choice": "auto", "temperature": 0.2}
    data = await _request("POST", base_url.rstrip("/") + "/chat/completions",
                          headers=_headers(encrypted_key), json=body)
    try:
        message = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("Provider response did not contain a valid tool-chat completion") from exc
    if not isinstance(message, dict):
        raise RuntimeError("Provider returned an invalid assistant message")
    return UsageDict(message, extract_provider_usage(data))

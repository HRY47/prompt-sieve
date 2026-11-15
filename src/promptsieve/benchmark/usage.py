"""Normalize reported usage without deriving provider tokens from text.

OpenAI input includes cache reads (and writes when separately reported).
Anthropic input excludes cache reads/writes. Reasoning is a subset of output;
it must never be billed a second time. Missing fields remain null.
"""
from __future__ import annotations

import json
import math


def number(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0:
        return value
    return None


def events(text: str) -> list[dict]:
    """Accept CLI JSON or JSONL. Reject malformed JSON rather than lose usage."""
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return [data]
    except ValueError:
        pass
    data = [json.loads(line) for line in text.splitlines() if line.strip()]
    if not all(isinstance(row, dict) for row in data):
        raise ValueError("CLI events must be JSON objects")
    return data


def _sum(rows, key):
    values = [r[key] for r in rows]
    return sum(values) if values and all(v is not None for v in values) else None


def normalize(raw: dict, provider: str) -> dict:
    if not isinstance(raw,dict):
        raise ValueError("usage must be an object")
    details = raw.get("output_tokens_details")
    if details is None:
        details = {}
    if not isinstance(details,dict):
        raise ValueError("token details must be an object")
    if provider == "codex":
        read = number(raw.get("cached_input_tokens"))
        write = number(raw.get("cache_write_input_tokens"))
        reasoning = number(raw.get("reasoning_output_tokens", details.get("reasoning_tokens")))
        total = number(raw.get("input_tokens"))
        uncached = total - read - (write or 0) if total is not None and read is not None else None
        cache = {}
    else:
        read = number(raw.get("cache_read_input_tokens"))
        write = number(raw.get("cache_creation_input_tokens"))
        reasoning = number(details.get("thinking_tokens"))
        uncached = number(raw.get("input_tokens"))
        total = uncached + read + write if None not in (uncached, read, write) else None
        cache = raw.get("cache_creation")
        if cache is None:
            cache = {}
        if not isinstance(cache,dict):
            raise ValueError("cache details must be an object")
    if uncached is not None and uncached < 0:
        raise ValueError("cache tokens exceed total input")
    return dict(input_tokens=total, uncached_input_tokens=uncached,
                output_tokens=number(raw.get("output_tokens")), reasoning_tokens=reasoning,
                cached_input_tokens=read, cache_write_tokens=write,
                cache_write_5m_tokens=number(cache.get("ephemeral_5m_input_tokens")),
                cache_write_1h_tokens=number(cache.get("ephemeral_1h_input_tokens")))


def parse_usage(stream: list[dict], provider: str) -> dict:
    if provider not in ("codex", "claude"):
        raise ValueError("provider must be codex or claude")
    if provider == "codex":
        raw = [e["usage"] for e in stream if e.get("type") == "turn.completed" and isinstance(e.get("usage"), dict)]
        rows = [normalize(r, provider) for r in raw]
        usage = {key: _sum(rows, key) for key in normalize({}, provider)}
        return dict(source="codex.turn.completed", reported=bool(rows), **usage,
                    completed_turns=len(rows), client_estimated_cost_usd=None,
                    failed=any(e.get("type") in ("error", "turn.failed") for e in stream),
                    models={}, unknown_fields=sorted({k for r in raw for k in r} - {
                        "input_tokens", "cached_input_tokens", "cache_write_input_tokens",
                        "output_tokens", "reasoning_output_tokens", "output_tokens_details"}))
    # Result usage is a session aggregate. Never add assistant/message_start
    # usage, streaming snapshots, or modelUsage on top of it.
    results = [e for e in stream if e.get("type") == "result"]
    if len(results) > 1:
        raise ValueError("expected one fresh Claude session result; resumed/cumulative data unsupported")
    result = results[0] if results else {}
    raw = result.get("usage") or {}
    models = {}
    for name, model in (result.get("modelUsage") or {}).items():
        models[name] = normalize(dict(input_tokens=model.get("inputTokens"),
            output_tokens=model.get("outputTokens"), cache_read_input_tokens=model.get("cacheReadInputTokens"),
            cache_creation_input_tokens=model.get("cacheCreationInputTokens")), "claude")
    return dict(source="claude.result.usage", reported=bool(raw), **normalize(raw, provider),
                completed_turns=result.get("num_turns"), models=models,
                client_estimated_cost_usd=number(result.get("total_cost_usd")),
                failed=bool(result.get("is_error")), unknown_fields=sorted(set(raw)-{
                    "input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens",
                    "cache_creation", "output_tokens_details", "server_tool_use", "service_tier", "inference_geo"}))


def estimate_cost(usage: dict, price: dict | None) -> dict:
    """List-price estimate only, never billing evidence or subscription savings."""
    out = dict(usd=None, basis="estimated_api_list_price", reason="missing usage or model price")
    if not price or not usage.get("reported"):
        return out
    if None in [usage.get(k) for k in ("uncached_input_tokens", "cached_input_tokens", "output_tokens")]:
        return out
    write = usage.get("cache_write_tokens")
    # Legacy Codex schemas have no separate cache-write category. A price card
    # must explicitly allow the zero-write assumption to cost such observations.
    assumptions = []
    if write is None:
        if not price.get("missing_cache_write_is_zero", False):
            return dict(out, reason="cache-write usage unavailable")
        write = 0
        assumptions.append("missing cache-write usage assumed zero")
    total = 0.0
    for key, rate in (("uncached_input_tokens", "input"), ("cached_input_tokens", "cached_input"), ("output_tokens", "output")):
        if number(price.get(rate)) is None:
            return dict(out, reason="missing pricing category")
        total += usage[key] * price[rate]
    if write:
        five, hour = usage.get("cache_write_5m_tokens"), usage.get("cache_write_1h_tokens")
        if five is not None and hour is not None and five+hour == write:
            if any(number(price.get(k)) is None for k in ("cache_write_5m", "cache_write_1h")):
                return dict(out, reason="missing cache-write rate")
            total += five*price["cache_write_5m"] + hour*price["cache_write_1h"]
        elif price.get("cache_write_ttl") in ("5m", "1h", "30m", "12h"):
            rate = price.get("cache_write_"+price["cache_write_ttl"])
            if number(rate) is None:
                return dict(out, reason="missing cache-write rate")
            total += write*rate
            assumptions.append("all cache writes assumed " + price["cache_write_ttl"])
        else:
            return dict(out, reason="cache-write TTL unavailable")
    return dict(out, usd=total/1_000_000, reason="", assumptions=assumptions)


def validate_prices(prices):
    if prices is None:
        return
    if prices.get("currency") != "USD" or prices.get("unit") != "per_1000000_tokens":
        raise ValueError("prices must specify USD per_1000000_tokens")
    if not prices.get("retrieved_on") or not isinstance(prices.get("models"),dict):
        raise ValueError("prices require a retrieval date and model map")
    for model,price in prices["models"].items():
        if not price.get("source") or not price.get("service_tier"):
            raise ValueError("each model price requires a documented source and service tier")
        if any(number(price.get(k)) is None for k in ("input","output","cached_input")):
            raise ValueError("invalid input, output or cache read price")

"""LLM provider abstraction (OpenAI-compatible chat completions over HTTPX).

Gemini (default), Groq, OpenRouter and OpenAI all expose OpenAI-compatible endpoints. The LLM is used
only to extract a structured intent; it never decides whether an order is placed and never sees
tokens or other users' data. Any failure returns None and the deterministic parser is used.
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass

import httpx

from app.config import get_settings

log = logging.getLogger("twiggy.llm")

DEFAULTS = {
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.5-flash"),
    "groq": ("https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"),
    "openrouter": ("https://openrouter.ai/api/v1", "openai/gpt-4o-mini"),
    "openai": ("https://api.openai.com/v1", "gpt-4o-mini"),
}


@dataclass
class LLMResult:
    data: dict
    input_tokens: int
    output_tokens: int
    latency_ms: int
    model: str


def configured() -> bool:
    s = get_settings()
    return s.llm_provider != "none" and bool(s.llm_api_key)


async def complete_json(system: str, user: str) -> LLMResult | None:
    s = get_settings()
    if not configured():
        return None
    base, model = DEFAULTS[s.llm_provider]
    base = s.llm_base_url or base
    model = s.llm_model or model
    body = {
        "model": model,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }
    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=s.llm_timeout_seconds) as client:
            r = await client.post(f"{base}/chat/completions", json=body,
                                  headers={"Authorization": f"Bearer {s.llm_api_key}"})
            r.raise_for_status()
            j = r.json()
        content = j["choices"][0]["message"]["content"]
        usage = j.get("usage") or {}
        return LLMResult(json.loads(content), int(usage.get("prompt_tokens", 0)),
                         int(usage.get("completion_tokens", 0)), int((time.perf_counter() - t0) * 1000), model)
    except Exception as exc:  # network, quota, bad JSON -> deterministic fallback
        log.warning("LLM call failed (%s); using deterministic parser", type(exc).__name__)
        return None


async def complete_text(system: str, user: str, max_tokens: int = 500) -> LLMResult | None:
    """Plain-text completion. Returns LLMResult with data={"text": ...}, or None on any failure."""
    s = get_settings()
    if not configured():
        return None
    base, model = DEFAULTS[s.llm_provider]
    base = s.llm_base_url or base
    model = s.llm_model or model
    body = {"model": model, "temperature": 0.4, "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=s.llm_timeout_seconds) as client:
            r = await client.post(f"{base}/chat/completions", json=body,
                                  headers={"Authorization": f"Bearer {s.llm_api_key}"})
            r.raise_for_status()
            j = r.json()
        text = (j["choices"][0]["message"]["content"] or "").strip()
        usage = j.get("usage") or {}
        return LLMResult({"text": text}, int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0)),
                         int((time.perf_counter() - t0) * 1000), model)
    except Exception as exc:
        log.warning("LLM text call failed (%s); using deterministic reply", type(exc).__name__)
        return None

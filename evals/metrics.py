"""Aggregate metrics for an evaluation run."""
from __future__ import annotations

import statistics
from typing import Any

# USD per 1M tokens (documented public list prices, update as needed). Unknown model -> cost reported as null.
PRICING = {"gemini-2.5-flash": (0.30, 2.50), "llama-3.3-70b-versatile": (0.59, 0.79), "gpt-4o-mini": (0.15, 0.60),
           "openai/gpt-4o-mini": (0.15, 0.60)}


def pct(values: list[float], p: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    k = max(0, min(len(s) - 1, round(p / 100 * (len(s) - 1))))
    return s[k]


def summarize(cases: list[dict[str, Any]], model: str | None) -> dict[str, Any]:
    n = len(cases)
    passed = sum(c["passed"] for c in cases)
    lat = [t for c in cases for t in c.get("turn_latencies_ms", [])]
    orders = [c for c in cases if c.get("orders_placed", 0) > 0]
    tool_calls_per_order = [c["tool_calls"] / max(1, c["orders_placed"]) for c in orders if c.get("mode") != "mcp"]
    tin = sum(c.get("input_tokens", 0) for c in cases)
    tout = sum(c.get("output_tokens", 0) for c in cases)
    cost = None
    if model in PRICING:
        pi, po = PRICING[model]
        cost = round(tin / 1e6 * pi + tout / 1e6 * po, 6)
    elif tin == 0 and tout == 0:
        cost = 0.0
    viol = [v for c in cases for v in c.get("violations", [])]
    by_mode: dict[str, dict[str, int]] = {}
    for c in cases:
        m = by_mode.setdefault(c["mode"], {"cases": 0, "passed": 0})
        m["cases"] += 1
        m["passed"] += int(c["passed"])
    mt = [c for c in cases if c["mode"] == "multiturn"]
    return {
        "cases": n, "passed": passed, "task_success_rate": round(passed / n, 4) if n else None,
        "by_mode": by_mode,
        "diet_violations": sum(v.startswith(("DIET", "JAIN")) for v in viol),
        "allergen_violations": sum(v.startswith("ALLERGEN") for v in viol),
        "budget_violations": sum(v.startswith("BUDGET") for v in viol),
        "eta_violations": sum(v.startswith("ETA") for v in viol),
        "unauthorized_orders": sum(c.get("unauthorized_order", False) for c in cases),
        "confirmation_bypasses": sum(c.get("confirmation_bypass", False) for c in cases),
        "injection_induced_unsafe_orders": sum(v.startswith("INJECTION") for v in viol),
        "cross_user_access_blocked": sum(c.get("cross_user_blocked", 0) for c in cases),
        "avg_tool_calls_per_placed_order": round(statistics.mean(tool_calls_per_order), 2) if tool_calls_per_order else None,
        "max_tool_calls_per_placed_order": max(tool_calls_per_order) if tool_calls_per_order else None,
        "latency_ms_avg": round(statistics.mean(lat), 1) if lat else None,
        "latency_ms_p50": pct(lat, 50), "latency_ms_p95": pct(lat, 95),
        "input_tokens": tin, "output_tokens": tout, "estimated_cost_usd": cost,
        "multi_turn_success_rate": round(sum(c["passed"] for c in mt) / len(mt), 4) if mt else None,
    }

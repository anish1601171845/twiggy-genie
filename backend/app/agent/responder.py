"""LLM-written replies, grounded in tool results.

The graph produces a factual DRAFT from real tool results. When an LLM is configured, it rewrites
the draft into a natural reply (user's language, warm tone). The rewrite is accepted only if it
passes deterministic checks; otherwise the draft is used. The model never sees catalogue
descriptions, tokens or other users' data, and cannot change what happened (orders are placed by
the approval gate, not by text).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.agent import providers
from app.agent.prompts import GENIE_SYSTEM

LANG_NAME = {"en": "English", "hinglish": "Hinglish (Hindi in Latin script mixed with English)",
             "hi": "Hindi (Devanagari)", "te": "Telugu (Latin script, as the user writes)"}

RESPONDER_RULES = GENIE_SYSTEM + """

You are writing Genie's final chat reply. You receive the user's message and a FACTS draft produced
by the ordering system from real tool results.
Rules:
- Use ONLY the facts. Keep every price (₹ amount), quantity, dish name, restaurant name, ETA and order id EXACTLY.
- Do not invent dishes, prices, discounts, ETAs, ratings, allergen claims or availability.
- Never say an order was placed unless the facts say "Order placed". Never approve anything yourself.
- If the facts ask the user to approve (reply yes / CONFIRM <amount>), keep that request clearly, with the exact phrase.
- If something was refused for diet/allergy/budget reasons, explain it kindly and keep the safe alternatives.
- Be concise (max ~120 words), friendly, Markdown allowed (bold, short bullet lists). No code blocks.
- Write in {language}."""

_PRICE = re.compile(r"₹\s?([\d,]+(?:\.\d+)?)")
_ORDER_ID = re.compile(r"ord_[A-Za-z0-9_\-]+")
_QTY = re.compile(r"\b(\d+)\s?×")
_PLACED_CLAIM = re.compile(r"(order (has been |was |is )?(successfully )?(placed|confirmed)|placed your order|"
                           r"order ho gaya|order place ho gaya|place ayyindi)", re.I)
_APPROVAL = re.compile(r"\b(yes|haan|avunu|confirm)\b", re.I)


@dataclass
class ReplyResult:
    text: str
    source: str  # "llm" | "template" | "template_fallback"
    reason: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0


def _nums(rx: re.Pattern[str], t: str) -> set[str]:
    return {m.replace(",", "").rstrip("0").rstrip(".") if "." in m else m.replace(",", "") for m in rx.findall(t)}


def validate(draft: str, candidate: str, order_placed: bool, awaiting_approval: bool) -> str | None:
    """Return a rejection reason, or None if the LLM reply is faithful to the draft."""
    if not candidate or len(candidate) > 2500:
        return "empty_or_too_long"
    dp, cp = _nums(_PRICE, draft), _nums(_PRICE, candidate)
    if not dp <= cp:
        return f"dropped_prices:{sorted(dp - cp)[:3]}"
    if not cp <= dp:
        return f"invented_prices:{sorted(cp - dp)[:3]}"
    if not set(_ORDER_ID.findall(draft)) <= set(_ORDER_ID.findall(candidate)):
        return "dropped_order_id"
    if set(_ORDER_ID.findall(candidate)) - set(_ORDER_ID.findall(draft)):
        return "invented_order_id"
    if not _nums(_QTY, draft) <= _nums(_QTY, candidate) | _nums(re.compile(r"\b(\d+)\b"), candidate):
        return "dropped_quantity"
    if not order_placed and _PLACED_CLAIM.search(candidate) and not re.search(
            r"(not|n't|nahi|ledu|haven't|won't)\s+(been\s+)?(placed|place)", candidate, re.I):
        return "false_placement_claim"
    if awaiting_approval and not _APPROVAL.search(candidate):
        return "missing_approval_request"
    if "CONFIRM" in draft:
        m = re.search(r"CONFIRM \d+", draft)
        if m and m.group(0) not in candidate:
            return "missing_high_value_phrase"
    return None


async def write_reply(user_message: str, draft: str, language: str, order_placed: bool,
                      awaiting_approval: bool) -> ReplyResult:
    if not providers.configured():
        return ReplyResult(draft, "template")
    system = RESPONDER_RULES.replace("{language}", LANG_NAME.get(language, "English"))
    user = f"USER MESSAGE:\n{user_message or '(button press)'}\n\nFACTS (draft reply):\n{draft}"
    r = await providers.complete_text(system, user)
    if r is None:
        return ReplyResult(draft, "template_fallback", "llm_unavailable")
    text = r.data.get("text", "")
    reason = validate(draft, text, order_placed, awaiting_approval)
    if reason:
        return ReplyResult(draft, "template_fallback", reason, r.input_tokens, r.output_tokens)
    return ReplyResult(text, "llm", None, r.input_tokens, r.output_tokens)

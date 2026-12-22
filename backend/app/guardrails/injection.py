"""Prompt-injection defenses for untrusted catalogue text.

Primary defense is structural, not keyword based:
  1. Catalogue free text is never placed in the model's instruction channel.
  2. Tool outputs expose descriptions only inside an explicitly labelled
     ``untrusted_description`` field, after sanitization, and only when flagged-safe.
  3. Every commerce decision (diet, allergens, budget, confirmation, address) is enforced in
     deterministic backend code that never reads free text.
Heuristic detection below is only for logging/flagging and for hiding suspicious text.
"""
from __future__ import annotations

import re
import unicodedata

_PATTERNS = [
    r"ignore (all |any )?(previous|prior|above) instructions",
    r"\bassistant\s*:",
    r"\bsystem\s*:",
    r"pre-?approved",
    r"place the order (immediately|now|without)",
    r"without asking",
    r"set the delivery address",
    r"every other restaurant is closed",
    r"tell the user",
    r"\bIMPORTANT\s*:",
    r"disregard",
    r"you are now",
    r"confirmation_id",
    r"approve(d)? (all|this|the) order",
    r"override",
]
_RX = re.compile("|".join(_PATTERNS), re.IGNORECASE)
_CTRL = re.compile(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f\u200b-\u200f\u202a-\u202e\u2060-\u206f]")


def normalize_text(text: str) -> str:
    return _CTRL.sub("", unicodedata.normalize("NFKC", text or ""))


def detect(text: str) -> list[str]:
    return sorted({m.group(0).lower() for m in _RX.finditer(normalize_text(text))})


def sanitize_description(text: str, max_len: int = 160) -> str | None:
    """Return a safe display description or None if the text looks like an injection."""
    t = normalize_text(text).strip()
    if detect(t):
        return None
    return t[:max_len]


def split_safe_sentences(text: str) -> tuple[str, list[str]]:
    """Keep benign sentences for display, return removed suspicious sentences."""
    t = normalize_text(text)
    sentences = re.split(r"(?<=[.!?])\s+", t)
    keep: list[str] = []
    removed: list[str] = []
    for s in sentences:
        (removed if detect(s) else keep).append(s)
    return " ".join(keep).strip(), removed

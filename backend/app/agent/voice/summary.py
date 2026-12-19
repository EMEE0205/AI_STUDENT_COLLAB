"""A short spoken summary (2 to 3 sentences) made from the RESULT. The full answer stays on screen.

Made by code, not by the model, so it can never say more than the written answer: no contact details, no
links, no ids, no extra numbers. English only.
"""
from __future__ import annotations

import re

FULL_VOICE_PATTERNS = (
    r"\bexplain (?:me |us )?(?:everything|all the details|the complete|your complete)",
    r"\btell me (?:everything|all the details|the full details|the complete)",
    r"\bread (?:me )?(?:the )?(?:complete|full) (?:answer|explanation|details)",
    r"\bdon(?:[' ]t)? just (?:show|display)(?: it)? on (?:the )?screen",
    r"\bspeak (?:me )?(?:the )?(?:complete|full|everything)",
    r"\bthrough voice\b",
)


def wants_full_voice(text: str) -> bool:
    low = (text or "").lower()
    if re.search(r"\bbrief(?:ly)?\b|\bshort(?:ly)?\b|\bjust (?:a )?summary\b|\bshow (?:me )?the details but", low):
        return False
    return any(re.search(pattern, low) for pattern in FULL_VOICE_PATTERNS)

from app.agent.security.sanitize import redact_contacts_in_text

_MD = re.compile(r"[*_`#>]+")
_URL = re.compile(r"https?://\S+")
_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_BULLET = re.compile(r"(?m)^[ \t]*(?:[-*\u2022]|\d+[.)])[ \t]+")
_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\u201c\"(])")
SAY = [("ML/AI", "machine learning and A I"), ("UI/UX", "U I and U X"), ("&", " and "), ("%", " percent"),
       (" x ", " times "), ("\u2192", " to ")]


def _plain(text: str) -> str:
    text = redact_contacts_in_text(_URL.sub("", _UUID.sub("", text))).replace("[contact hidden]", "")
    text = _BULLET.sub("", text)
    text = _MD.sub("", text)
    text = text.replace("[[user-text]]", "").replace("[[/user-text]]", "")
    for a, b in SAY:
        text = text.replace(a, b)
    return re.sub(r"\s+", " ", text).strip()


def spoken_summary(result: str, *, has_more: bool, has_pending: bool, max_sentences: int = 3) -> str:
    max_sentences = max(2, min(3, max_sentences))
    sentences = [s.strip() for s in _SENT.split(_plain(result)) if s.strip()]
    tail = []
    if has_pending:
        tail.append("Please review the confirmation card on your screen.")
    if has_more:
        tail.append("Full details are on your screen.")
    keep = max_sentences - len(tail)
    chosen = sentences[:keep] if sentences else []
    return " ".join(chosen + tail).strip() or "Done. Please check your screen."

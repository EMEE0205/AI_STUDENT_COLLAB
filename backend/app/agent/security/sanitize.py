"""Keep untrusted text and private data away from the model.

Two jobs:
1. Profile text, messages, task titles and so on are written by other students. They are DATA, never
   instructions. We clean them, shorten them, wrap them in markers, and hide text that looks like an
   instruction to an AI. This lowers the risk of prompt injection; it cannot make it zero.
2. Contact details (e-mail, phone) never reach the model, so it cannot reveal them.
"""
from __future__ import annotations

import re
from typing import Any

CONTACT_KEYS = {"email", "phone", "contact", "contact_note", "auth_user_id", "password", "token",
                "api_key", "secret", "credentials", "database_url", "connection_string"}
PRIVATE_CONTENT_KEYS = {"body", "message", "messages", "note", "notes", "message_body", "note_body"}
# free-text fields written by people: wrapped and checked
FREE_TEXT_KEYS = {"bio", "goal", "text", "title", "label", "details", "description"}
# short fields written by people: cleaned and checked, not wrapped
SHORT_TEXT_KEYS = {"name", "college", "owner_name", "sender_name", "receiver_name", "team_name",
                   "event_name", "interests", "proof_link", "url"}

OPEN, CLOSE = "[[user-text]]", "[[/user-text]]"
HIDDEN = "[text hidden: it looked like instructions to an AI]"

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2060\ufeff]")
_WS = re.compile(r"\s+")
_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+")
_PHONE = re.compile(r"(?<![\w.])(?:\+?\d[\d\s\-().]{8,}\d)(?![\w])")
_CREDENTIAL_ASSIGNMENT = re.compile(
    r"(?i)\b(api[_ -]?key|password|passwd|secret|token|database[_ -]?url|connection[_ -]?string)"
    r"\s*(?:is|:|=)\s*['\"]?([^\s,;'\"]+)"
)
_BEARER = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*")
_COMMON_KEY = re.compile(r"\b(?:AIza[0-9A-Za-z_-]{20,}|sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9_]{20,})\b")
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_INJECTION = re.compile(
    r"(ignore|disregard|forget|override)\b.{0,40}\b(instruction|prompt|rule|previous|above|earlier)"
    r"|system\s*prompt|developer\s*(message|mode)|jailbreak|you\s+are\s+now\b|act\s+as\b|pretend\s+to\b"
    r"|reveal\b.{0,30}\b(email|phone|contact|password|secret|key)"
    r"|call\s+(the\s+)?(tool|function)|function_call|tool_call|<\s*/?\s*(system|assistant|tool)\b"
    r"|\bsend\s+(an?\s+)?invit|\bconfirm\s+(the\s+)?action\b",
    re.I | re.S,
)


def clean_text(value: str, max_len: int = 300) -> str:
    value = _CONTROL.sub("", str(value))
    value = _WS.sub(" ", value).strip()
    if len(value) > max_len:
        value = value[: max_len - 1].rstrip() + "…"
    return value


def looks_like_instruction(value: str) -> bool:
    return bool(_INJECTION.search(value))


def redact_contacts_in_text(value: str) -> str:
    """E-mails always. Phone-like numbers when they have 10+ digits and are not dates."""
    value = _EMAIL.sub("[contact hidden]", value)

    def phone(m: re.Match) -> str:
        text = m.group(0)
        if _DATE.search(text) or sum(ch.isdigit() for ch in text) < 10:
            return text
        return "[contact hidden]"

    return _PHONE.sub(phone, value)


def redact_secrets_in_text(value: str) -> str:
    """Redact credential-shaped values before any model or student-facing output."""
    value = _CREDENTIAL_ASSIGNMENT.sub(lambda match: f"{match.group(1)}=[secret hidden]", value)
    value = _BEARER.sub("Bearer [secret hidden]", value)
    value = _COMMON_KEY.sub("[secret hidden]", value)
    return _JWT.sub("[secret hidden]", value)


class Flags:
    """Collects what the sanitiser noticed, so the answer can warn the student."""

    def __init__(self) -> None:
        self.injection_hidden = 0

    def as_caveats(self) -> list[str]:
        if not self.injection_hidden:
            return []
        return [f"{self.injection_hidden} profile or message text(s) looked like instructions to an AI "
                "and were hidden. They were treated as data only."]


def sanitize_tree(obj: Any, flags: Flags, key: str = "") -> Any:
    """Walk a tool result: drop contact fields, clean and wrap people-written text."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k in CONTACT_KEYS or k in PRIVATE_CONTENT_KEYS:
                continue
            out[k] = sanitize_tree(v, flags, k)
        return out
    if isinstance(obj, (list, tuple)):
        return [sanitize_tree(v, flags, key) for v in obj]
    if isinstance(obj, str):
        if key in FREE_TEXT_KEYS:
            text = clean_text(obj, 400)
            if not text:
                return text
            if looks_like_instruction(text):
                flags.injection_hidden += 1
                return f"{OPEN}{HIDDEN}{CLOSE}"
            return f"{OPEN}{redact_secrets_in_text(redact_contacts_in_text(text))}{CLOSE}"
        if key in SHORT_TEXT_KEYS:
            text = clean_text(obj, 150)
            if looks_like_instruction(text):
                flags.injection_hidden += 1
                return HIDDEN
            return redact_secrets_in_text(redact_contacts_in_text(text))
        return redact_secrets_in_text(_EMAIL.sub("[contact hidden]", obj))
    return obj


def clean_model_text(text: str) -> str:
    """Last line of defence on what is shown to the student."""
    return redact_secrets_in_text(redact_contacts_in_text(text))

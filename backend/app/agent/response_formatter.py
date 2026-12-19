"""RESULT / REASONING / DATA USED / CAVEAT, and the number check.

The model writes RESULT and REASONING. The app writes DATA USED and the standard CAVEATS from what the tools
really returned, so those two parts cannot be invented by the model.

Verification: every number in the model's text must appear in a tool result of this turn (as is, as a
percentage of a 0..1 value, or as a count of items). Numbers that cannot be traced are reported, and the
loop asks the model once to fix them. We call the numbers "traceable to the calculation". We never claim
the answer is 100% accurate: the data itself is self-declared.
"""
from __future__ import annotations

import re
from typing import Iterable

from app.agent.security.sanitize import clean_model_text

_LABEL = re.compile(r"(?im)^[ \t]*[#*_ ]*?(result|reasoning|data used|caveats?)[#*_ ]*:[#*_ ]*")
_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_LIST_MARK = re.compile(r"(?m)^[ \t]*(?:\d+[.)]|[-*\u2022])[ \t]+")
_NUM = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)")
_MARKUP = re.compile(r"\[\[/?user-text\]\]")


# ------------------------------------------------------------------ sections
def parse_sections(text: str) -> dict:
    text = _MARKUP.sub("", (text or "").strip())
    marks = list(_LABEL.finditer(text))
    if not marks:
        return {"result": text, "reasoning": "", "caveat": ""}
    out = {"result": "", "reasoning": "", "caveat": ""}
    head = text[: marks[0].start()].strip()
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        body = text[m.end():end].strip()
        key = m.group(1).lower()
        key = "caveat" if key.startswith("caveat") else ("result" if key == "result" else "reasoning" if key == "reasoning" else None)
        if key:
            out[key] = (out[key] + "\n" + body).strip()
    if head and not out["result"]:
        out["result"] = head
    return out


# ------------------------------------------------------------------ number verification
def _walk_numbers(obj, vals: set, text_parts: list) -> None:
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        vals.add(float(obj))
        if isinstance(obj, float) and 0 <= obj <= 1:
            vals.add(obj * 100)
    elif isinstance(obj, str):
        text_parts.append(_UUID.sub(" ", obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            _walk_numbers(v, vals, text_parts)
    elif isinstance(obj, (list, tuple)):
        vals.add(float(len(obj)))
        for v in obj:
            _walk_numbers(v, vals, text_parts)


def allowed_numbers(results: Iterable, extra: Iterable[float] = ()) -> list[float]:
    vals: set[float] = set(extra)
    strings: list[str] = []
    for r in results:
        if r.ok:
            _walk_numbers(r.data, vals, strings)
            _walk_numbers(r.args, vals, strings)
            if r.pending:
                _walk_numbers(r.pending.details, vals, strings)
    for s in strings:
        for m in _NUM.finditer(s):
            vals.add(float(m.group(1)))
    return sorted(vals)


def _decimals(token: str) -> int:
    return len(token.split(".")[1]) if "." in token else 0


def _traceable(token: str, allowed: list[float]) -> bool:
    t, d = float(token), _decimals(token)
    for a in allowed:
        if abs(t - a) < 1e-9:
            return True
        if a >= 10 and abs(t - a) <= 0.5 * 10 ** -d + 1e-9:        # 93 for 93.3
            return True
        if d > 0 and abs(t - a) <= 0.5 * 10 ** -d + 1e-9:          # 0.9 for 0.87
            return True
    return False


def untraceable_numbers(text: str, allowed: list[float]) -> tuple[int, list[str]]:
    """(how many numbers were checked, the ones that could not be traced to a tool result)."""
    body = _LIST_MARK.sub("", _UUID.sub(" ", _MARKUP.sub("", text or "")))
    tokens = [m.group(1) for m in _NUM.finditer(body)]
    bad = []
    for tok in tokens:
        if not _traceable(tok, allowed) and tok not in bad:
            bad.append(tok)
    return len(tokens), bad[:8]


# ------------------------------------------------------------------ the final reply
SCORING_TOOLS = {"find_teammates", "explain_match", "skill_percentage", "suggest_roles", "team_gaps"}
DATA_TOOLS_NOT_NEEDING_CAVEAT = {"open_page", "app_help"}


def build_reply(*, result: str, reasoning: str, extra_caveat: str, results: list, mode: str,
                fallback_reason: str | None, untraceable: list[str], checked: int, steps: int,
                pending: list, ui_actions: list, spoken: str, spoken_full: str = "", voice_full_requested: bool = False,
                action_minutes: int = 5) -> dict:
    result = clean_model_text(result).strip() or "I could not put an answer together. Please try again."
    reasoning = clean_model_text(reasoning).strip()
    spoken = clean_model_text(spoken).strip()
    spoken_full = clean_model_text(spoken_full).strip()

    used, seen = [], set()
    for r in results:
        if r.ok and r.summary and r.summary not in seen:
            seen.add(r.summary)
            used.append(f"{r.summary}. Read {r.fetched_at}" + (" (kept for up to a minute: static data)" if r.cached else ""))
    caveats: list[str] = []
    for r in results:
        for c in r.caveats:
            if c not in caveats:
                caveats.append(c)
        if not r.ok and r.error:
            caveats.append(f"The lookup '{r.name}' did not work: {r.error}")
    data_tools = [r for r in results if r.ok and r.name not in DATA_TOOLS_NOT_NEEDING_CAVEAT]
    if data_tools:
        caveats.append("Numbers were checked against the tool results, so they are traceable to the calculation. "
                       "Profile data is self-declared, so treat scores as a guide, not a guarantee.")
    if untraceable:
        caveats.append("I could not trace these numbers to a tool result, so please double-check them: "
                       + ", ".join(untraceable) + ".")
    if pending:
        caveats.append(f"Nothing has been changed yet. A change happens only when you press Confirm "
                       f"(the card stays valid for about {action_minutes} minutes).")
    if mode == "rule_based":
        why = {"no_api_key": "no AI key is set", "quota": "the AI service quota is used up for now",
               "timeout": "the AI service was too slow", "auth": "the AI service rejected the key",
               "server": "the AI service had a problem", "sdk_missing": "the AI library is not installed",
               "disabled": "the assistant's AI model is switched off"}.get(fallback_reason or "", "the AI service could not be reached")
        caveats.append(f"Basic mode: {why}, so this answer comes from fixed rules and may be less flexible.")
    if extra_caveat.strip():
        caveats.append(clean_model_text(extra_caveat).strip())
    if not used and not data_tools:
        used.append("No app data was needed for this answer.")

    def clean_action(value):
        if isinstance(value, dict):
            return {key: clean_action(item) for key, item in value.items()}
        if isinstance(value, list):
            return [clean_action(item) for item in value]
        if isinstance(value, str):
            return clean_model_text(value)
        return value

    return {
        "mode": mode, "fallback_reason": fallback_reason,
        "result": result, "reasoning": reasoning, "data_used": used, "caveat": caveats,
        "ui_actions": ui_actions,
        "pending_actions": [clean_action(p.public()) for p in pending],
        "tools": [{"name": r.name, "ok": r.ok, "ms": r.ms, "cached": r.cached} for r in results],
        "verification": {"numbers_checked": checked, "not_traced": untraceable},
        "steps": steps, "spoken_summary": spoken, "spoken_full": spoken_full or spoken,
        "voice_full_requested": voice_full_requested,
        "text": result + (("\n" + reasoning) if reasoning else ""),
    }

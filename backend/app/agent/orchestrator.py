"""One chat request, start to finish. Yields progress events; the last one is {"type": "final", "reply": {...}}.

Order: clean the input -> (model loop with tools | rule-based mode) -> RESULT/REASONING -> number check (one
repair try) -> build the reply with DATA USED and CAVEAT -> short spoken summary -> audit.
"""
from __future__ import annotations

import logging
from typing import Callable, Iterator, Optional

from app.agent import fallback
from app.agent.config import AgentSettings
from app.agent.errors import LLMUnavailable
from app.agent.instructions import build_system_instruction
from app.agent.loop_controller import LoopOutcome, run_loop
from app.agent.models import ToolContext
from app.agent.response_formatter import allowed_numbers, build_reply, parse_sections, untraceable_numbers
from app.agent.security.audit import audit_agent
from app.agent.security.confirm import PendingStore
from app.agent.security.ratelimit import RateLimiter
from app.agent.security.sanitize import clean_text
from app.agent.tool_registry import ToolRegistry
from app.agent.voice.summary import spoken_summary, wants_full_voice

log = logging.getLogger("aceteamup.agent")


class AgentRuntime:
    """Holds what lives between requests: tools, the Confirm-card store, the rate limiter, the model client."""

    def __init__(self, registry: ToolRegistry, settings: AgentSettings, llm_factory: Callable[[], object]):
        self.registry = registry
        self.settings = settings
        self.llm_factory = llm_factory
        self.store = PendingStore(settings.agent_action_ttl_s, settings.agent_undo_ttl_s)
        self.limiter = RateLimiter(settings.agent_rate_limit_per_min)

    # ---- input cleaning
    def clean_history(self, history: list[dict]) -> list[dict]:
        out: list[dict] = []
        for h in history[-self.settings.agent_history_turns * 2:]:
            role = "model" if h.get("role") == "assistant" else ("user" if h.get("role") == "user" else None)
            text = clean_text(h.get("text", ""), self.settings.agent_max_message_chars)
            if not role or not text:
                continue
            if out and out[-1]["role"] == role:
                out[-1]["text"] += "\n" + text
            else:
                out.append({"role": role, "text": text})
        while out and out[0]["role"] != "user":
            out.pop(0)
        if out and out[-1]["role"] == "user":
            out.pop()                      # the new message is added separately
        return out

    # ---- one request
    def stream(self, *, me: dict, pool, app_settings, message: str, history: list, page: dict,
               voice: bool) -> Iterator[dict]:
        s = self.settings
        message = clean_text(message, s.agent_max_message_chars)
        ctx = ToolContext(me=me, pool=pool, settings=app_settings, agent_settings=s, page=page, voice=voice,
                          pending_store=self.store)
        direct = fallback.direct_answer(message)
        if direct:
            result, reasoning = direct
            reply = self._reply(result, reasoning, "", [], "ai", None, 0, voice,
                                full_voice_requested=wants_full_voice(message))
            audit_agent(pool, me["id"], "chat", {"mode": "ai", "tools": [], "steps": 0, "pending": 0})
            yield {"type": "final", "reply": reply}
            return
        outcome: Optional[LoopOutcome] = None
        mode, reason = "ai", None
        llm = self.llm_factory() if s.agent_enabled else None
        if llm is None or not llm.available():
            mode, reason = "rule_based", ("disabled" if not s.agent_enabled else "no_api_key")
        else:
            messages = self.clean_history(history) + [{"role": "user", "text": message}]
            system = build_system_instruction(me["name"], page, voice)
            try:
                outcome = yield from run_loop(llm, self.registry, ctx, messages, system, s.steps, s.agent_max_tool_calls)
            except LLMUnavailable as exc:
                log.warning("LLM unavailable: %s %s", exc.reason, exc.detail)
                mode, reason, outcome = "rule_based", exc.reason, None

        if mode == "rule_based":
            yield {"type": "status", "text": "Basic mode: using fixed rules…"}
            results, result, reasoning = fallback.run(message, ctx, self.registry)
            reply = self._reply(result, reasoning, "", results, mode, reason, 0, voice,
                                full_voice_requested=wants_full_voice(message))
        else:
            reply = yield from self._ai_reply(outcome, llm, ctx, voice, message)
        audit_agent(pool, me["id"], "chat", {"mode": mode, "tools": [t["name"] for t in reply["tools"]],
                                            "steps": reply["steps"], "pending": len(reply["pending_actions"])})
        yield {"type": "final", "reply": reply}

    def _ai_reply(self, outcome: LoopOutcome, llm, ctx: ToolContext, voice: bool, message: str):
        s = self.settings
        sections = parse_sections(outcome.text)
        extra = [s.agent_action_ttl_s / 60, s.agent_undo_ttl_s / 60]
        allowed = allowed_numbers(outcome.results, extra)
        checked, bad = untraceable_numbers(sections["result"] + "\n" + sections["reasoning"], allowed)
        yield {"type": "status", "text": "Checking the numbers against the data…"}
        if bad and outcome.llm_calls < s.steps and any(r.ok for r in outcome.results):
            fix = ("Some numbers in your answer are not in the tool results: " + ", ".join(bad) +
                   ". Rewrite the answer naturally, with no rigid labels, using ONLY numbers from the tool "
                   "results. Do not call tools.")
            outcome.messages.append({"role": "model", "text": outcome.text})
            outcome.messages.append({"role": "user", "text": fix})
            outcome.llm_calls += 1
            try:
                text = "".join(v for k, v in llm.stream_turn(outcome.messages, [], build_system_instruction(
                    ctx.me["name"], ctx.page, voice), False) if k == "text")
                if text.strip():
                    sections = parse_sections(text)
                    checked, bad = untraceable_numbers(sections["result"] + "\n" + sections["reasoning"], allowed)
            except LLMUnavailable:
                pass
        if bad and any(r.ok for r in outcome.results):          # still not traceable: write it from the data
            result, reasoning = fallback.render(outcome.results)
            if "Here is what I found" not in result:
                sections = {"result": result, "reasoning": reasoning, "caveat": ""}
                checked, bad = 0, []
        if outcome.pending and not sections["result"].strip():
            sections["result"] = "I prepared the change. Please review the card and press Confirm."
        if not sections["result"].strip() and not outcome.text.strip():
            result, reasoning = fallback.render(outcome.results)
            sections = {"result": result, "reasoning": reasoning, "caveat": ""}
        return self._reply(sections["result"], sections["reasoning"], sections["caveat"], outcome.results, "ai", None,
                           outcome.llm_calls, voice, checked, bad, outcome,
                           full_voice_requested=wants_full_voice(message))

    def _reply(self, result, reasoning, caveat, results, mode, reason, steps, voice, checked=0, bad=None, outcome=None,
               full_voice_requested=False):
        pending = [r.pending for r in results if r.pending]
        ui = []
        for r in results:
            for a in r.ui_actions:
                if a not in ui:
                    ui.append(a)
        has_more = bool(reasoning.strip()) or len(result) > 220 or bool(ui)
        spoken = spoken_summary(result, has_more=has_more, has_pending=bool(pending),
                                max_sentences=self.settings.voice_summary_max_sentences)
        spoken_full = " ".join(part for part in (clean_text(result, 4000), clean_text(reasoning, 4000),
                                                 clean_text(caveat, 2000)) if part)
        return build_reply(result=result, reasoning=reasoning, extra_caveat=caveat, results=results, mode=mode,
                           fallback_reason=reason, untraceable=bad or [], checked=checked, steps=steps,
                           pending=pending, ui_actions=ui, spoken=spoken, spoken_full=spoken_full,
                           voice_full_requested=full_voice_requested,
                           action_minutes=max(1, self.settings.agent_action_ttl_s // 60))

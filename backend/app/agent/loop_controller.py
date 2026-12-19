"""The bounded tool-calling loop.

At most `max_steps` model calls (never more than 5). The last step runs with tools switched off, so the
model must answer with what it has. Tools of one step run in parallel. The loop is a generator: it yields
progress events (for streaming) and returns a LoopOutcome.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Iterator

from app.agent.models import ToolCall, ToolContext, ToolResult
from app.agent.tool_registry import ToolRegistry


@dataclass
class LoopOutcome:
    text: str = ""
    results: list = field(default_factory=list)       # every ToolResult, in the order it ran
    llm_calls: int = 0
    stopped: str = "answered"                         # answered | step_limit | tool_limit
    messages: list = field(default_factory=list)

    @property
    def ui_actions(self) -> list:
        seen, out = set(), []
        for r in self.results:
            for a in r.ui_actions:
                key = json.dumps(a, sort_keys=True)
                if key not in seen:
                    seen.add(key)
                    out.append(a)
        return out

    @property
    def pending(self) -> list:
        return [r.pending for r in self.results if r.pending]


def run_loop(llm, registry: ToolRegistry, ctx: ToolContext, messages: list, system: str,
             max_steps: int, max_tool_calls: int) -> Iterator[dict]:
    out = LoopOutcome(messages=messages)
    budget = max_tool_calls
    memo: dict[str, ToolResult] = {}
    max_steps = max(1, min(5, max_steps))

    for step in range(1, max_steps + 1):
        allow_tools = step < max_steps and budget > 0
        yield {"type": "status", "text": "Thinking…" if step == 1 else "Working it out…"}
        text_parts, calls, raw = [], [], None
        out.llm_calls += 1
        for kind, value in llm.stream_turn(messages, registry.declarations() if allow_tools else [], system, allow_tools):
            if kind == "text":
                text_parts.append(value)
                yield {"type": "token", "text": value}
            elif kind == "calls":
                calls.extend(value)
            elif kind == "done":
                raw = value.get("raw")
        text = "".join(text_parts)

        if not calls or not allow_tools:
            out.text = text
            out.stopped = "answered" if not calls else ("tool_limit" if budget <= 0 else "step_limit")
            return out

        messages.append({"role": "model", "text": text, "calls": calls, "raw": raw})
        ordered: list[tuple[ToolCall, str]] = []
        fresh: list[ToolCall] = []
        for call in calls:
            key = f"{call.name}:{json.dumps(call.args, sort_keys=True, default=str)}"
            ordered.append((call, key))
            if key not in memo and all(key != k for _, k in [(c, f"{c.name}:{json.dumps(c.args, sort_keys=True, default=str)}") for c in fresh]):
                if budget > 0:
                    fresh.append(call)
                    budget -= 1
        for call in fresh:
            spec = registry.get(call.name)
            yield {"type": "tool_start", "name": call.name, "label": spec.label if spec and spec.label else call.name}
        for call, result in zip(fresh, registry.execute_many(fresh, ctx)):
            memo[f"{call.name}:{json.dumps(call.args, sort_keys=True, default=str)}"] = result
            out.results.append(result)
            yield {"type": "tool_done", "name": call.name, "ok": result.ok, "ms": result.ms, "cached": result.cached}
        responses = []
        for call, key in ordered:
            result = memo.get(key) or ToolResult(call.name, False, error="Too many tool calls in one question. "
                                                 "Answer with what you already have.")
            responses.append({"name": call.name, "response": result.for_llm()})
        messages.append({"role": "tool", "results": responses})
    return out

"""The language model behind a small provider-neutral interface.

`LLMClient.stream_turn()` yields:
    ("text", "some words")        a piece of the answer as it is written
    ("calls", [ToolCall, ...])    the model wants these tools run
    ("done", {"raw": ...})        the turn is finished (`raw` is provider-specific, kept for the next turn)

GeminiClient is the real adapter (official `google-genai` SDK, the key stays on the server). Tests and the
rule-based mode do not need it. Automatic function calling is switched OFF: our own loop runs the tools, so
we control the step limit, the permissions and the confirmation rules.
"""
from __future__ import annotations

import logging
from typing import Any, Iterator, Optional, Protocol

from app.agent.errors import LLMUnavailable
from app.agent.models import ToolCall

log = logging.getLogger("aceteamup.agent")


class LLMClient(Protocol):
    name: str

    def available(self) -> bool: ...

    def stream_turn(self, messages: list[dict], tools: list[dict], system: str,
                    allow_tools: bool = True) -> Iterator[tuple]: ...


# ------------------------------------------------------------------ schema conversion
_TYPE = {"string": "STRING", "integer": "INTEGER", "number": "NUMBER", "boolean": "BOOLEAN",
         "array": "ARRAY", "object": "OBJECT"}


def to_gemini_schema(spec: dict) -> dict:
    """Our small JSON schema -> the subset Gemini accepts (uppercase types; no format/length keys)."""
    out: dict[str, Any] = {"type": _TYPE[spec.get("type", "string")]}
    desc = spec.get("description", "")
    if spec.get("format") == "uuid":
        desc = (desc + " An id (UUID) returned by a tool.").strip()
    if desc:
        out["description"] = desc
    if "enum" in spec:
        out["enum"] = [str(v) for v in spec["enum"]]
    for key in ("minimum", "maximum"):
        if key in spec:
            out[key] = spec[key]
    if spec.get("type") == "array":
        out["items"] = to_gemini_schema(spec.get("items", {"type": "string"}))
    if spec.get("type") == "object":
        props = spec.get("properties", {})
        if props:
            out["properties"] = {k: to_gemini_schema(v) for k, v in props.items()}
        if spec.get("required"):
            out["required"] = list(spec["required"])
    return out


class GeminiClient:
    name = "gemini"

    def __init__(self, api_key: str, model: str, timeout_s: float = 25.0):
        self.api_key = api_key
        self.model = model
        self.timeout_s = timeout_s
        self._client = None

    def available(self) -> bool:
        return bool(self.api_key.strip())

    def _sdk(self):
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:       # package missing
            raise LLMUnavailable("sdk_missing", "Install the google-genai package (pip install google-genai).") from exc
        return genai, types

    def _get_client(self):
        if self._client is None:
            genai, types = self._sdk()
            self._client = genai.Client(api_key=self.api_key,
                                        http_options=types.HttpOptions(timeout=int(self.timeout_s * 1000)))
        return self._client

    # ---- conversion of our messages to Gemini contents
    def _contents(self, messages: list[dict]):
        _, types = self._sdk()
        out = []
        for m in messages:
            role = m["role"]
            if role == "user":
                out.append(types.Content(role="user", parts=[types.Part(text=m["text"])]))
            elif role == "model":
                if m.get("raw") is not None:
                    out.append(m["raw"])          # keeps thought signatures exactly as Gemini sent them
                else:
                    parts = [types.Part(text=m["text"])] if m.get("text") else []
                    parts += [types.Part.from_function_call(name=c.name, args=c.args) for c in m.get("calls", [])]
                    out.append(types.Content(role="model", parts=parts))
            elif role == "tool":
                out.append(types.Content(role="user", parts=[
                    types.Part.from_function_response(name=r["name"], response={"result": r["response"]})
                    for r in m["results"]]))
        return out

    def stream_turn(self, messages, tools, system, allow_tools=True) -> Iterator[tuple]:
        if not self.available():
            raise LLMUnavailable("no_api_key", "GEMINI_API_KEY is not set.")
        _, types = self._sdk()
        cfg: dict[str, Any] = {"system_instruction": system, "temperature": 0.2,
                               "automatic_function_calling": types.AutomaticFunctionCallingConfig(disable=True)}
        if allow_tools and tools:
            cfg["tools"] = [types.Tool(function_declarations=[
                types.FunctionDeclaration(name=t["name"], description=t["description"],
                                          parameters=to_gemini_schema(t["parameters"])) for t in tools])]
        config = types.GenerateContentConfig(**cfg)
        parts_seen: list = []
        calls: list[ToolCall] = []
        try:
            stream = self._get_client().models.generate_content_stream(
                model=self.model, contents=self._contents(messages), config=config)
            for chunk in stream:
                cand = (chunk.candidates or [None])[0]
                content = getattr(cand, "content", None)
                for part in (getattr(content, "parts", None) or []):
                    parts_seen.append(part)
                    if getattr(part, "thought", False):
                        continue                          # never show the model's private thinking
                    if part.function_call:
                        calls.append(ToolCall(part.function_call.name, dict(part.function_call.args or {}),
                                              getattr(part.function_call, "id", None)))
                    elif part.text:
                        yield ("text", part.text)
        except LLMUnavailable:
            raise
        except Exception as exc:         # noqa: BLE001
            raise _classify(exc) from exc
        if calls:
            yield ("calls", calls)
        raw = types.Content(role="model", parts=parts_seen) if parts_seen else None
        yield ("done", {"raw": raw})


def _classify(exc: Exception) -> LLMUnavailable:
    """Turn any SDK or network error into a short, honest reason (never the key, never a stack trace)."""
    text = f"{type(exc).__name__} {exc}".lower()
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code == 429 or "resource_exhausted" in text or "quota" in text or "rate limit" in text:
        return LLMUnavailable("quota", "The AI service rate limit or free quota is used up for now.")
    if code in (401, 403) or "api key" in text or "permission" in text or "unauthenticated" in text:
        return LLMUnavailable("auth", "The AI service did not accept the API key.")
    if "timeout" in text or "timed out" in text or "deadline" in text:
        return LLMUnavailable("timeout", "The AI service took too long to answer.")
    if code and int(code) >= 500:
        return LLMUnavailable("server", "The AI service had a problem on its side.")
    return LLMUnavailable("error", "The AI service could not be reached.")


def collect_turn(stream: Iterator[tuple], on_text=None) -> dict:
    """Drain one turn: {"text": str, "calls": [ToolCall], "raw": provider object}."""
    text, calls, raw = [], [], None
    for kind, value in stream:
        if kind == "text":
            text.append(value)
            if on_text:
                on_text(value)
        elif kind == "calls":
            calls.extend(value)
        elif kind == "done":
            raw = value.get("raw")
    return {"text": "".join(text), "calls": calls, "raw": raw}

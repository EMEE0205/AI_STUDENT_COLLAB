"""Tool specs, argument validation and safe execution.

- The model only ever sees the tool names, descriptions and JSON schemas.
- Arguments are validated here; the student's identity is NEVER an argument (it comes from the login).
- Read and UI tools run at once, several in parallel, each with its own database connection and inside a
  READ ONLY transaction when the tool says it is read-only. Write tools only prepare a Confirm card.
- Results are cleaned (contacts removed, people-written text marked) before the model sees them.
- Static data (roles, skills, events, app help) is cached for a short time. Student data never is.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

from app.agent.errors import ToolError
from app.agent.models import ToolCall, ToolContext, ToolResult, ToolSpec
from app.agent.security.sanitize import Flags, sanitize_tree

log = logging.getLogger("aceteamup.agent")

_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}


# ------------------------------------------------------------------ argument validation
def validate_args(schema: dict, args: Any) -> dict:
    """Check arguments against a small JSON-schema subset. Raises ToolError with a plain message."""
    if args is None:
        args = {}
    if not isinstance(args, dict):
        raise ToolError("Arguments must be an object.", "bad_arguments")
    props = schema.get("properties", {})
    unknown = [k for k in args if k not in props]
    if unknown:
        raise ToolError(f"Unknown argument(s): {', '.join(unknown)}. Allowed: {', '.join(props) or 'none'}.",
                        "bad_arguments")
    out = {}
    for key, value in args.items():
        if value is None:
            continue
        out[key] = _check(props[key], value, key)
    missing = [k for k in schema.get("required", []) if k not in out]
    if missing:
        raise ToolError(f"Missing required argument(s): {', '.join(missing)}.", "bad_arguments")
    return out


def _check(spec: dict, value: Any, path: str) -> Any:
    kind = spec.get("type", "string")
    if kind == "integer" and isinstance(value, float) and value.is_integer():
        value = int(value)                    # Gemini sends whole numbers as floats
    if kind == "number" and isinstance(value, bool):
        raise ToolError(f"'{path}' must be a number.", "bad_arguments")
    expected = _TYPES[kind]
    if isinstance(value, bool) and kind != "boolean":
        raise ToolError(f"'{path}' must be of type {kind}.", "bad_arguments")
    if not isinstance(value, expected):
        raise ToolError(f"'{path}' must be of type {kind}.", "bad_arguments")
    if kind == "string":
        value = value.strip()
        if len(value) > spec.get("maxLength", 500):
            raise ToolError(f"'{path}' is too long (max {spec.get('maxLength', 500)} characters).", "bad_arguments")
        if spec.get("minLength", 0) > len(value):
            raise ToolError(f"'{path}' must not be empty.", "bad_arguments")
        if spec.get("format") == "uuid":
            try:
                value = str(UUID(value))
            except ValueError:
                raise ToolError(f"'{path}' must be an id returned by a tool (a UUID), not a name.", "bad_arguments")
        if "enum" in spec and value not in spec["enum"]:
            raise ToolError(f"'{path}' must be one of: {', '.join(map(str, spec['enum']))}.", "bad_arguments")
    if kind in ("integer", "number"):
        if "minimum" in spec and value < spec["minimum"]:
            raise ToolError(f"'{path}' must be at least {spec['minimum']}.", "bad_arguments")
        if "maximum" in spec and value > spec["maximum"]:
            raise ToolError(f"'{path}' must be at most {spec['maximum']}.", "bad_arguments")
    if kind == "array":
        if len(value) > spec.get("maxItems", 30):
            raise ToolError(f"'{path}' has too many items (max {spec.get('maxItems', 30)}).", "bad_arguments")
        item_spec = spec.get("items", {"type": "string"})
        value = [_check(item_spec, v, f"{path}[]") for v in value]
    return value


# ------------------------------------------------------------------ registry
class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}
        self._cache: dict[str, tuple[float, dict]] = {}
        self._lock = threading.Lock()

    def register(self, spec: ToolSpec) -> None:
        if spec.name in self._tools:
            raise ValueError(f"Tool {spec.name} is registered twice")
        self._tools[spec.name] = spec

    def get(self, name: str) -> Optional[ToolSpec]:
        return self._tools.get(name)

    @property
    def names(self) -> list[str]:
        return list(self._tools)

    def declarations(self) -> list[dict]:
        """What the model is shown."""
        return [{"name": t.name, "description": t.description, "parameters": t.parameters}
                for t in self._tools.values()]

    # ---- one call
    def execute(self, call: ToolCall, ctx: ToolContext) -> ToolResult:
        spec = self._tools.get(call.name)
        started = time.perf_counter()
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        if spec is None:
            return ToolResult(call.name, False, error=f"There is no tool called '{call.name}'.", args=call.args,
                              fetched_at=now)
        try:
            args = validate_args(spec.parameters, call.args)
        except ToolError as exc:
            return ToolResult(call.name, False, error=exc.message, args=call.args, fetched_at=now)

        cache_key = None
        if spec.cacheable:
            cache_key = f"{spec.name}:{json.dumps(args, sort_keys=True, default=str)}"
            hit = self._cache_get(cache_key, ctx.agent_settings.agent_cache_ttl_s)
            if hit is not None:
                res = hit
                return ToolResult(spec.name, True, data=res["data"], summary=res["summary"], caveats=res["caveats"],
                                  ms=int((time.perf_counter() - started) * 1000), cached=True, args=args,
                                  fetched_at=res["fetched_at"])
        try:
            with ctx.pool.connection() as conn:
                if spec.readonly:
                    conn.execute("SET TRANSACTION READ ONLY")
                raw = spec.handler(ctx, conn, args)
        except ToolError as exc:
            return ToolResult(spec.name, False, error=exc.message, args=args, fetched_at=now,
                              ms=int((time.perf_counter() - started) * 1000))
        except Exception as exc:     # noqa: BLE001  (HTTPException from the app's own checks lands here too)
            status = getattr(exc, "status_code", None)
            if status is None:
                log.exception("tool %s failed", spec.name)
                return ToolResult(spec.name, False, error="That lookup failed unexpectedly. Please try again.",
                                  args=args, fetched_at=now, ms=int((time.perf_counter() - started) * 1000))
            from app.agent.backend import http_error_text
            return ToolResult(spec.name, False, error=http_error_text(exc), args=args, fetched_at=now,
                              ms=int((time.perf_counter() - started) * 1000))

        result = self._finish(spec, raw, args, now, ctx, started)
        if cache_key and result.ok:
            self._cache_put(cache_key, {"data": result.data, "summary": result.summary,
                                        "caveats": result.caveats, "fetched_at": now})
        return result

    def _finish(self, spec: ToolSpec, raw: dict, args: dict, now: str, ctx: ToolContext, started: float) -> ToolResult:
        from app.agent.backend import to_jsonable
        raw = dict(raw or {})
        ui = raw.pop("_ui", [])
        caveats = list(raw.pop("_caveats", []))
        summary = raw.pop("_summary", "")
        pending = raw.pop("_pending", None)
        flags = Flags()
        data = sanitize_tree(to_jsonable(raw), flags)
        caveats += flags.as_caveats()
        limit = ctx.agent_settings.agent_max_tool_result_chars
        text = json.dumps(data, default=str)
        if len(text) > limit:
            data = {"truncated": True, "note": "The result was too long and was cut. Ask for a narrower search.",
                    "partial": text[: limit - 300]}
            caveats.append("One result was too long and was shortened.")
        return ToolResult(spec.name, True, data=data, ui_actions=ui, caveats=caveats, summary=summary,
                          pending=pending, ms=int((time.perf_counter() - started) * 1000), args=args, fetched_at=now)

    # ---- several calls at once
    def execute_many(self, calls: list[ToolCall], ctx: ToolContext) -> list[ToolResult]:
        """Run the calls in parallel (each on its own connection) and keep the model's order."""
        if not calls:
            return []
        if len(calls) == 1:
            return [self.execute(calls[0], ctx)]
        timeout = ctx.agent_settings.agent_tool_timeout_s
        results: list[Optional[ToolResult]] = [None] * len(calls)
        pool = ThreadPoolExecutor(max_workers=min(len(calls), 4), thread_name_prefix="agent-tool")
        try:
            futures = [pool.submit(self.execute, c, ctx) for c in calls]
            for i, fut in enumerate(futures):
                try:
                    results[i] = fut.result(timeout=timeout)
                except FutureTimeout:
                    results[i] = ToolResult(calls[i].name, False, error="That lookup took too long.", args=calls[i].args)
        finally:
            pool.shutdown(wait=False, cancel_futures=True)
        return [r for r in results if r is not None]

    # ---- cache for static data
    def _cache_get(self, key: str, ttl: int) -> Optional[dict]:
        with self._lock:
            item = self._cache.get(key)
            if item and item[0] + ttl > time.time():
                return item[1]
            self._cache.pop(key, None)
        return None

    def _cache_put(self, key: str, value: dict) -> None:
        with self._lock:
            if len(self._cache) > 200:
                self._cache.clear()
            self._cache[key] = (time.time(), value)

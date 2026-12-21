"""HTTP API of the agent. All endpoints need the same login as the rest of the app.

POST /api/agent/chat                      one JSON answer
POST /api/agent/chat/stream               the same, as server-sent events (status, tool progress, tokens, final)
POST /api/agent/actions/{id}/confirm      the Confirm button (the ONLY way a prepared change runs)
POST /api/agent/actions/{id}/cancel       the Cancel button
POST /api/agent/actions/{id}/undo         Undo, for a short time
GET  /api/agent/status                    mode, limits and what voice is (and is not)
"""
from __future__ import annotations

import json
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.agent import actions as actions_mod
from app.agent.backend import Identity, current_student, get_identity, get_settings
from app.agent.config import AgentSettings, get_agent_settings
from app.agent.errors import ActionError
from app.agent.llm_client import GeminiClient
from app.agent.orchestrator import AgentRuntime
from app.agent.security.permissions import clean_page_context
from app.agent.tools import build_registry
from app.agent.voice.contract import VOICE_CAPABILITIES

router = APIRouter(prefix="/api/agent", tags=["agent"])
MAX_CHAT_MESSAGE_CHARS = 4000


class HistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=MAX_CHAT_MESSAGE_CHARS)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_CHAT_MESSAGE_CHARS)
    history: list[HistoryItem] = Field(default_factory=list, max_length=40)
    context: Optional[dict] = None
    voice: bool = False


def get_runtime(request: Request) -> AgentRuntime:
    rt = getattr(request.app.state, "agent_runtime", None)
    if rt is None:
        settings = get_agent_settings()
        override = getattr(request.app.state, "agent_llm", None)     # tests plug a fake model in here
        factory = (lambda: override) if override is not None else (
            lambda: GeminiClient(settings.gemini_api_key, settings.gemini_model, settings.agent_llm_timeout_s))
        rt = AgentRuntime(build_registry(), settings, factory)
        request.app.state.agent_runtime = rt
    return rt


def _student(request: Request, identity: Identity):
    """Resolve the logged-in student on a short-lived connection (streaming must not hold a request connection)."""
    with request.app.state.pool.connection() as conn:
        return current_student(identity=identity, conn=conn)


def _prepare(request: Request, body: ChatIn, identity: Identity, rt: AgentRuntime):
    me = _student(request, identity)
    if not rt.limiter.allow(str(me["id"])):
        raise HTTPException(429, "You are sending messages very fast. Wait a few seconds and try again.")
    message_limit = min(MAX_CHAT_MESSAGE_CHARS, max(1, rt.settings.agent_max_message_chars))
    if len(body.message) > message_limit:
        raise HTTPException(422, f"Your question must be {message_limit} characters or fewer.")
    page = clean_page_context(body.context)
    return me, dict(me=me, pool=request.app.state.pool, app_settings=get_settings(), message=body.message,
                    history=[h.model_dump() for h in body.history], page=page, voice=body.voice)


@router.get("/status")
def status(request: Request, identity: Identity = Depends(get_identity), rt: AgentRuntime = Depends(get_runtime)):
    s = rt.settings
    llm = rt.llm_factory()
    ai = s.agent_enabled and llm is not None and llm.available()
    return {
        "enabled": s.agent_enabled, "mode": "ai" if ai else "rule_based",
        "model": s.gemini_model if ai else None,
        "limits": {"max_steps": s.steps, "messages_per_minute": s.agent_rate_limit_per_min,
                   "message_chars": min(MAX_CHAT_MESSAGE_CHARS, max(1, s.agent_max_message_chars)),
                   "confirm_minutes": s.agent_action_ttl_s // 60,
                   "undo_minutes": s.agent_undo_ttl_s // 60},
        "tools": rt.registry.names, "voice": VOICE_CAPABILITIES,
    }


@router.post("/chat")
def chat(body: ChatIn, request: Request, identity: Identity = Depends(get_identity),
         rt: AgentRuntime = Depends(get_runtime)):
    _, kwargs = _prepare(request, body, identity, rt)
    final = None
    for event in rt.stream(**kwargs):
        if event["type"] == "final":
            final = event["reply"]
    return final


@router.post("/chat/stream")
def chat_stream(body: ChatIn, request: Request, identity: Identity = Depends(get_identity),
                rt: AgentRuntime = Depends(get_runtime)):
    _, kwargs = _prepare(request, body, identity, rt)

    def events():
        try:
            for event in rt.stream(**kwargs):
                yield f"event: {event['type']}\ndata: {json.dumps(event, default=str)}\n\n"
        except Exception:      # noqa: BLE001
            err = {"type": "error", "message": "The assistant hit a problem. Please try again."}
            yield f"event: error\ndata: {json.dumps(err)}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def _action(request: Request, identity: Identity, rt: AgentRuntime, fn):
    me = _student(request, identity)
    try:
        return fn(me)
    except ActionError as exc:
        raise HTTPException(exc.status, exc.message)


@router.post("/actions/{action_id}/confirm")
def confirm(action_id: str, request: Request, identity: Identity = Depends(get_identity),
            rt: AgentRuntime = Depends(get_runtime)):
    return _action(request, identity, rt, lambda me: actions_mod.confirm(
        request.app.state.pool, get_settings(), rt.settings, rt.store, me, action_id))


@router.post("/actions/{action_id}/cancel")
def cancel(action_id: str, request: Request, identity: Identity = Depends(get_identity),
           rt: AgentRuntime = Depends(get_runtime)):
    return _action(request, identity, rt, lambda me: actions_mod.cancel(request.app.state.pool, rt.store, me, action_id))


@router.post("/actions/{action_id}/undo")
def undo(action_id: str, request: Request, identity: Identity = Depends(get_identity),
         rt: AgentRuntime = Depends(get_runtime)):
    return _action(request, identity, rt, lambda me: actions_mod.undo(
        request.app.state.pool, get_settings(), rt.settings, rt.store, me, action_id))

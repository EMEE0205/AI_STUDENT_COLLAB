"""Plain data classes. No framework imports here."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional


@dataclass
class ToolCall:
    name: str
    args: dict
    id: Optional[str] = None


@dataclass
class ToolSpec:
    """One tool the model may call.

    kind:  "read"   look something up (runs at once, in parallel when several are asked for)
           "ui"     change what the student sees (open a page). Read-like: runs at once.
           "write"  prepare a change. NEVER executes: it creates a Confirm/Cancel card for the student.
    """
    name: str
    description: str
    parameters: dict                       # JSON schema (object)
    handler: Callable[..., dict]           # handler(ctx, conn, args) -> dict
    kind: str = "read"
    label: str = ""                        # short status text, for example "Searching teammates"
    cacheable: bool = False                # static data only (never student-specific data)
    readonly: bool = True                  # run inside a READ ONLY transaction


@dataclass
class ToolContext:
    """Who is asking and what they may use. `me` always comes from the login, never from the model."""
    me: dict
    pool: Any
    settings: Any                          # the app's Settings (weights, limits)
    agent_settings: Any
    page: dict = field(default_factory=dict)   # where the student is in the app (validated)
    voice: bool = False
    pending_store: Any = None                  # Confirm/Cancel cards (write tools only prepare these)


@dataclass
class PendingAction:
    token: str
    student_id: str
    action: str
    args: dict
    summary: str
    details: list
    undoable: bool
    undo_note: str
    created: float
    expires: float
    state: str = "pending"                 # pending | done | cancelled | undone | expired
    result: Optional[dict] = None
    undo_payload: Optional[dict] = None
    undo_expires: float = 0.0

    def public(self) -> dict:
        return {
            "action_id": self.token, "action": self.action, "summary": self.summary,
            "details": self.details, "undoable": self.undoable, "undo_note": self.undo_note,
            "state": self.state, "expires_in": max(0, int(self.expires - _now())),
        }


def _now() -> float:
    import time
    return time.time()


@dataclass
class ToolResult:
    name: str
    ok: bool
    data: dict = field(default_factory=dict)
    error: str = ""
    ui_actions: list = field(default_factory=list)
    caveats: list = field(default_factory=list)
    summary: str = ""                      # what was read, in plain words (goes into "Data used")
    pending: Optional[PendingAction] = None
    ms: int = 0
    cached: bool = False
    args: dict = field(default_factory=dict)
    fetched_at: str = ""

    def for_llm(self) -> dict:
        if not self.ok:
            return {"ok": False, "error": self.error}
        out = {"ok": True, **self.data}
        if self.pending:
            out["awaiting_user_confirmation"] = True
        return out

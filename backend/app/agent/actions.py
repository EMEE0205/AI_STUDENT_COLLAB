"""Write actions: prepare -> student presses Confirm -> execute -> optional undo.

The model can only PREPARE a change (tools in tools/writes.py). Preparing checks the rules and shows exactly
what would happen, but changes nothing. The student then presses Confirm in the screen, which calls
`confirm()` through a separate HTTP request. Executing calls the app's own route functions with the
student's row, so every existing permission check runs again at that moment.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional

from app.agent.errors import ActionError, ToolError
from app.agent.models import PendingAction, ToolContext, ToolSpec
from app.agent.security.audit import audit_agent


@dataclass
class Prepared:
    args: dict                      # normalised arguments (ids resolved) that will be executed
    summary: str                    # one sentence: what will happen
    details: list                   # lines shown on the Confirm card
    undoable: bool = False
    undo_note: str = ""


@dataclass
class ActionDef:
    name: str
    description: str
    parameters: dict
    prepare: Callable[[ToolContext, Any, dict], Prepared]
    execute: Callable[[ToolContext, Any, dict], tuple]       # -> (result dict, undo payload or None)
    undo: Optional[Callable[[ToolContext, Any, dict], str]] = None
    label: str = "Preparing the change"


ACTIONS: dict[str, ActionDef] = {}


def register_action(defn: ActionDef) -> ActionDef:
    ACTIONS[defn.name] = defn
    return defn


def tool_spec_for(defn: ActionDef) -> ToolSpec:
    """The model sees a write tool; calling it creates a Confirm card and nothing else."""

    def handler(ctx: ToolContext, conn, args: dict) -> dict:
        if ctx.pending_store is None:
            raise ToolError("Changes are not available right now.")
        prepared = defn.prepare(ctx, conn, args)
        item = ctx.pending_store.create(
            student_id=str(ctx.me["id"]), action=defn.name, args=prepared.args, summary=prepared.summary,
            details=prepared.details, undoable=prepared.undoable and defn.undo is not None,
            undo_note=prepared.undo_note)
        return {
            "status": "prepared_waiting_for_the_confirm_button",
            "what_will_happen": prepared.summary,
            "details": prepared.details,
            "can_be_undone": item.undoable,
            "instruction_for_you": (
                "NOTHING HAS BEEN DONE YET. A Confirm / Cancel card is now on the student's screen. Tell the "
                "student to review it and press Confirm. Never say the change is done. A typed or spoken 'yes' "
                "does not confirm it: only the Confirm button does."),
            "_pending": item,
            "_summary": f"Prepared (not executed): {prepared.summary}",
        }

    return ToolSpec(name=defn.name, description=defn.description + " PREPARES the change only; the student must "
                    "press Confirm on screen.", parameters=defn.parameters, handler=handler, kind="write",
                    label=defn.label)


def confirm(pool, settings, agent_settings, store, me: dict, token: str) -> dict:
    """Run a prepared action. Called only from the Confirm button's endpoint."""
    sid = str(me["id"])
    item = store.begin_confirm(sid, token)
    defn = ACTIONS.get(item.action)
    if defn is None:
        store.finish(item, False, None, None)
        raise ActionError("This action is no longer available.", 410)
    ctx = ToolContext(me=me, pool=pool, settings=settings, agent_settings=agent_settings)
    try:
        with pool.connection() as conn:
            result, undo_payload = defn.execute(ctx, conn, item.args)
    except Exception as exc:        # noqa: BLE001
        store.finish(item, False, None, None)
        status = getattr(exc, "status_code", None)
        if status is None:
            raise ActionError("The change could not be completed. Nothing was changed.", 500)
        from app.agent.backend import http_error_text
        raise ActionError(http_error_text(exc), status)
    store.finish(item, True, result, undo_payload)
    audit_agent(pool, me["id"], "action_confirmed", {"action": item.action, "action_id": token[:8]})
    return {"state": "done", "message": result.get("message", "Done."), "result": result,
            "undoable": bool(undo_payload) and item.undoable,
            "undo_expires_in": agent_settings.agent_undo_ttl_s if (undo_payload and item.undoable) else 0,
            "action": item.public()}


def cancel(pool, store, me: dict, token: str) -> dict:
    item = store.cancel(str(me["id"]), token)
    audit_agent(pool, me["id"], "action_cancelled", {"action": item.action, "action_id": token[:8]})
    return {"state": "cancelled", "message": "Cancelled. Nothing was changed."}


def undo(pool, settings, agent_settings, store, me: dict, token: str) -> dict:
    item = store.begin_undo(str(me["id"]), token)
    defn = ACTIONS[item.action]
    ctx = ToolContext(me=me, pool=pool, settings=settings, agent_settings=agent_settings)
    try:
        with pool.connection() as conn:
            message = defn.undo(ctx, conn, item.undo_payload)
    except Exception as exc:        # noqa: BLE001
        store.finish_undo(item, False)
        status = getattr(exc, "status_code", None)
        from app.agent.backend import http_error_text
        raise ActionError(http_error_text(exc) if status else "The undo could not be completed.", status or 500)
    store.finish_undo(item, True)
    audit_agent(pool, me["id"], "action_undone", {"action": item.action, "action_id": token[:8]})
    return {"state": "undone", "message": message}

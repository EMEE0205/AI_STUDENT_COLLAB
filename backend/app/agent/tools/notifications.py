"""Notifications and settings (read), and the blocked list."""
from __future__ import annotations

from app.agent import backend as app
from app.agent.models import ToolSpec
from app.agent.tools._common import schema


def list_notifications(ctx, conn, a):
    res = app.notifications_router.list_notifications(unread_only=a.get("unread_only", False),
                                                      limit=a.get("limit", 10), me=ctx.me, conn=conn)
    items = [{"type": n["type"], "message": n["message"], "is_read": n["is_read"], "created_at": n["created_at"]}
             for n in res["notifications"]]
    settings = app.notifications_router.get_settings_route(me=ctx.me, conn=conn)
    return {"unread_count": res["unread_count"], "notifications": items, "settings": settings,
            "_summary": f"{res['unread_count']} unread notifications (read live)"}


def list_blocks(ctx, conn, a):
    rows = app.safety_router.my_blocks(me=ctx.me, conn=conn)
    return {"blocked": [{"student_id": str(r["id"]), "name": r["name"]} for r in rows], "count": len(rows),
            "_summary": f"{len(rows)} blocked students"}


SPECS = [
    ToolSpec("list_notifications", "The student's notifications, the unread count and their notification settings.",
             schema({"unread_only": {"type": "boolean"}, "limit": {"type": "integer", "minimum": 1, "maximum": 30}}),
             list_notifications, label="Reading notifications"),
    ToolSpec("list_blocks", "Students the logged-in student has blocked.", schema({}), list_blocks,
             label="Reading your blocked list"),
]

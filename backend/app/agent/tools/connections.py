"""Connection and unread-chat summaries. Conversation and shared-note contents are never returned."""
from __future__ import annotations

from app.agent import backend as app
from app.agent.models import ToolSpec
from app.agent.tools._common import schema


def list_connections(ctx, conn, a):
    rows = conn.execute(
        """SELECT c.id, c.requester_id, c.addressee_id, c.status::text AS status, c.created_at,
                  other.name AS other_name, other.college AS other_college
           FROM connections c
           JOIN students other ON other.id = CASE WHEN c.requester_id = %s THEN c.addressee_id
                                                   ELSE c.requester_id END
           WHERE (c.requester_id = %s OR c.addressee_id = %s)
             AND (%s::text IS NULL OR c.status = %s)
             AND NOT EXISTS (SELECT 1 FROM blocks b
                             WHERE (b.blocker_id = c.requester_id AND b.blocked_id = c.addressee_id)
                                OR (b.blocker_id = c.addressee_id AND b.blocked_id = c.requester_id))
           ORDER BY c.created_at DESC LIMIT 50""",
        (ctx.me["id"], ctx.me["id"], ctx.me["id"], a.get("status"), a.get("status")),
    ).fetchall()
    items = [{
        "connection_id": str(row["id"]),
        "student_id": str(row["addressee_id"] if row["requester_id"] == ctx.me["id"] else row["requester_id"]),
        "student_name": row["other_name"],
        "college": row["other_college"],
        "status": row["status"],
        "sent_by_you": row["requester_id"] == ctx.me["id"],
        "created_at": row["created_at"],
    } for row in rows]
    return {"connections": items, "count": len(items),
            "_summary": f"{len(items)} connections or requests (message contents omitted)"}


def get_unread_chat_counts(ctx, conn, a):
    rows = conn.execute(
        """SELECT c.id, c.kind::text AS kind, t.name AS team_name, other.name AS other_name,
                  count(m.id) AS unread_count
           FROM conversation_members cm
           JOIN conversations c ON c.id = cm.conversation_id
           LEFT JOIN teams t ON t.id = c.team_id
           LEFT JOIN connections x ON x.id = c.connection_id
           LEFT JOIN students other ON other.id = CASE
               WHEN x.requester_id = cm.student_id THEN x.addressee_id ELSE x.requester_id END
           LEFT JOIN messages m ON m.conversation_id = c.id AND m.sender_id <> cm.student_id
               AND m.created_at > cm.last_read_at AND m.deleted_at IS NULL
           WHERE cm.student_id = %s
             AND (c.kind = 'team' OR NOT EXISTS (
                 SELECT 1 FROM blocks b
                 WHERE (b.blocker_id = x.requester_id AND b.blocked_id = x.addressee_id)
                    OR (b.blocker_id = x.addressee_id AND b.blocked_id = x.requester_id)))
             AND (c.kind <> 'team' OR EXISTS (
                 SELECT 1 FROM team_members tm WHERE tm.team_id = c.team_id AND tm.student_id = cm.student_id))
           GROUP BY c.id, c.kind, t.name, other.name
           ORDER BY unread_count DESC, c.id""",
        (ctx.me["id"],),
    ).fetchall()
    items = [{"conversation_id": str(row["id"]), "kind": row["kind"],
              "title": row["team_name"] if row["kind"] == "team" else row["other_name"],
              "unread_count": row["unread_count"]} for row in rows]
    return {"conversations": items, "total_unread": sum(row["unread_count"] for row in rows),
            "_summary": "Unread chat counts only; message contents were not read"}


SPECS = [
    ToolSpec("list_connections", "List the student's accepted connections and pending requests without returning request-note text.",
             schema({"status": {"type": "string", "enum": ["pending", "accepted", "declined", "withdrawn"]}}),
             list_connections, label="Checking your connections"),
    ToolSpec("get_unread_chat_counts", "Get unread message counts per conversation without reading any message contents.",
             schema({}), get_unread_chat_counts, label="Checking unread chats"),
]

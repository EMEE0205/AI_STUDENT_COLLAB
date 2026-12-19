"""Polling-based direct and team chat endpoints."""
import re
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from psycopg import Connection

from app.auth import current_student
from app.db import get_conn
from app.schemas import MessageCreate, MessageReport
from app.services.audit import audit
from app.services.profiles import is_blocked

router = APIRouter(tags=["chat"])
MESSAGE_RATE_LIMIT = 30
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def _conversation(conn: Connection, conversation_id: UUID, student_id: UUID) -> dict:
    row = conn.execute(
        """SELECT c.*, cm.last_read_at, t.name AS team_name,
                  x.requester_id, x.addressee_id, x.status::text AS connection_status
           FROM conversations c
           JOIN conversation_members cm ON cm.conversation_id = c.id AND cm.student_id = %s
           LEFT JOIN teams t ON t.id = c.team_id
           LEFT JOIN connections x ON x.id = c.connection_id
           WHERE c.id = %s""",
        (student_id, conversation_id),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Conversation not found")
    if row["kind"] == "team":
        member = conn.execute(
            "SELECT 1 FROM team_members WHERE team_id = %s AND student_id = %s",
            (row["team_id"], student_id),
        ).fetchone()
        if not member:
            raise HTTPException(404, "Conversation not found")
    elif is_blocked(conn, row["requester_id"], row["addressee_id"]):
        raise HTTPException(404, "Conversation not found")
    return row


def _can_send(row: dict) -> bool:
    return row["kind"] == "team" or row["connection_status"] == "accepted"


@router.get("/api/chats")
def list_chats(me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    rows = conn.execute(
        """SELECT c.id, c.kind::text AS kind, c.team_id, c.connection_id, c.created_at,
                  t.name AS team_name, x.requester_id, x.addressee_id,
                  x.status::text AS connection_status,
                  other.id AS other_id, other.name AS other_name,
                  last.id AS last_message_id, last.sender_id AS last_sender_id,
                  CASE WHEN last.deleted_at IS NULL THEN last.body ELSE 'Message deleted' END AS last_body,
                  last.created_at AS last_created_at,
                  (SELECT count(*) FROM messages unread
                   WHERE unread.conversation_id = c.id AND unread.sender_id <> cm.student_id
                     AND unread.created_at > cm.last_read_at AND unread.deleted_at IS NULL) AS unread_count
           FROM conversation_members cm
           JOIN conversations c ON c.id = cm.conversation_id
           LEFT JOIN teams t ON t.id = c.team_id
           LEFT JOIN connections x ON x.id = c.connection_id
           LEFT JOIN students other ON other.id = CASE
               WHEN x.requester_id = cm.student_id THEN x.addressee_id ELSE x.requester_id END
           LEFT JOIN LATERAL (
               SELECT id, sender_id, body, deleted_at, created_at
               FROM messages WHERE conversation_id = c.id
               ORDER BY created_at DESC, id DESC LIMIT 1
           ) last ON true
           WHERE cm.student_id = %s
             AND (c.kind = 'team' OR NOT EXISTS (
                 SELECT 1 FROM blocks b
                 WHERE (b.blocker_id = x.requester_id AND b.blocked_id = x.addressee_id)
                    OR (b.blocker_id = x.addressee_id AND b.blocked_id = x.requester_id)
             ))
             AND (c.kind <> 'team' OR EXISTS (
                 SELECT 1 FROM team_members tm WHERE tm.team_id = c.team_id AND tm.student_id = cm.student_id
             ))
           ORDER BY COALESCE(last.created_at, c.created_at) DESC""",
        (me["id"],),
    ).fetchall()
    return [
        {
            "id": row["id"],
            "kind": row["kind"],
            "team_id": row["team_id"],
            "connection_id": row["connection_id"],
            "title": row["team_name"] if row["kind"] == "team" else row["other_name"],
            "other_student": (
                {"id": row["other_id"], "name": row["other_name"]}
                if row["kind"] == "direct" else None
            ),
            "last_message": (
                {"id": row["last_message_id"], "sender_id": row["last_sender_id"],
                 "body": row["last_body"], "created_at": row["last_created_at"]}
                if row["last_message_id"] else None
            ),
            "unread_count": row["unread_count"],
            "can_send": row["kind"] == "team" or row["connection_status"] == "accepted",
        }
        for row in rows
    ]


@router.get("/api/chats/{conversation_id}/messages")
def list_messages(
    conversation_id: UUID,
    after: Optional[UUID] = Query(None),
    me: dict = Depends(current_student),
    conn: Connection = Depends(get_conn),
):
    _conversation(conn, conversation_id, me["id"])
    cursor = None
    if after:
        cursor = conn.execute(
            "SELECT created_at, id FROM messages WHERE id = %s AND conversation_id = %s",
            (after, conversation_id),
        ).fetchone()
        if not cursor:
            raise HTTPException(404, "Message cursor not found")
    query = """SELECT id, sender_id, body, created_at, deleted_at
               FROM messages WHERE conversation_id = %s"""
    params: list = [conversation_id]
    if cursor:
        query += " AND (created_at, id) > (%s, %s)"
        params.extend((cursor["created_at"], cursor["id"]))
    query += " ORDER BY created_at DESC, id DESC LIMIT 100"
    rows = conn.execute(query, params).fetchall()
    return [
        {"id": row["id"], "sender_id": row["sender_id"],
         "body": None if row["deleted_at"] else row["body"],
         "deleted": row["deleted_at"] is not None, "created_at": row["created_at"]}
        for row in reversed(rows)
    ]


@router.post("/api/chats/{conversation_id}/messages", status_code=201)
def send_message(conversation_id: UUID, body: MessageCreate,
                 me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    conversation = _conversation(conn, conversation_id, me["id"])
    if not _can_send(conversation):
        raise HTTPException(403, "This conversation is read-only because the connection is no longer active")
    message = _CONTROL_CHARS.sub("", body.body).strip()
    if not message or len(message) > 1000:
        raise HTTPException(422, "Message must contain 1 to 1000 characters")

    conn.execute(
        "SELECT pg_advisory_xact_lock(hashtext(%s)::bigint)",
        (str(me["id"]),),
    )
    sent = conn.execute(
        "SELECT count(*) AS count FROM messages WHERE sender_id = %s AND created_at > now() - interval '1 minute'",
        (me["id"],),
    ).fetchone()["count"]
    if sent >= MESSAGE_RATE_LIMIT:
        raise HTTPException(429, "Message limit reached (30 per minute). Try again shortly.")
    row = conn.execute(
        """INSERT INTO messages (conversation_id, sender_id, body)
           VALUES (%s, %s, %s)
           RETURNING id, sender_id, body, created_at""",
        (conversation_id, me["id"], message),
    ).fetchone()
    audit(conn, me["id"], "chat_message_sent",
          {"conversation_id": str(conversation_id), "message_id": str(row["id"])})
    return row


@router.post("/api/chats/{conversation_id}/read", status_code=204)
def mark_read(conversation_id: UUID, me: dict = Depends(current_student),
              conn: Connection = Depends(get_conn)):
    _conversation(conn, conversation_id, me["id"])
    conn.execute(
        "UPDATE conversation_members SET last_read_at = now() WHERE conversation_id = %s AND student_id = %s",
        (conversation_id, me["id"]),
    )
    return Response(status_code=204)


@router.delete("/api/messages/{message_id}", status_code=204)
def delete_message(message_id: UUID, me: dict = Depends(current_student),
                   conn: Connection = Depends(get_conn)):
    message = conn.execute(
        "SELECT id, conversation_id, sender_id FROM messages WHERE id = %s",
        (message_id,),
    ).fetchone()
    if not message:
        raise HTTPException(404, "Message not found")
    _conversation(conn, message["conversation_id"], me["id"])
    if message["sender_id"] != me["id"]:
        raise HTTPException(403, "You can only delete your own messages")
    conn.execute("UPDATE messages SET deleted_at = now() WHERE id = %s AND deleted_at IS NULL", (message_id,))
    audit(conn, me["id"], "chat_message_deleted", {"message_id": str(message_id)})
    return Response(status_code=204)


@router.post("/api/messages/{message_id}/report", status_code=201)
def report_message(message_id: UUID, body: MessageReport,
                   me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    message = conn.execute(
        "SELECT id, conversation_id, sender_id FROM messages WHERE id = %s",
        (message_id,),
    ).fetchone()
    if not message:
        raise HTTPException(404, "Message not found")
    _conversation(conn, message["conversation_id"], me["id"])
    if message["sender_id"] == me["id"]:
        raise HTTPException(422, "You cannot report your own message")
    details = body.details.strip() if body.details else ""
    details = f"{details}\nMessage ID: {message_id}".strip()
    report = conn.execute(
        """INSERT INTO reports (reporter_id, target_id, reason, details)
           VALUES (%s, %s, %s, %s) RETURNING id""",
        (me["id"], message["sender_id"], body.reason, details),
    ).fetchone()
    audit(conn, me["id"], "chat_message_reported",
          {"message_id": str(message_id), "report_id": str(report["id"])})
    return {"reported": True, "report_id": report["id"]}

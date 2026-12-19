"""Student connection requests and accepted connections."""
from typing import Literal, Optional
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg import Connection

from app.auth import current_student
from app.config import get_settings
from app.db import get_conn
from app.schemas import ConnectionCreate, ConnectionRespond
from app.services.audit import audit
from app.services.notify import notify
from app.services.profiles import is_blocked
from app.services.rate_limits import outbound_requests_today

router = APIRouter(prefix="/api/connections", tags=["connections"])


def _find_pair(conn: Connection, a: UUID, b: UUID, *, lock: bool = False):
    sql = """SELECT * FROM connections
             WHERE LEAST(requester_id, addressee_id) = LEAST(%s::uuid, %s::uuid)
               AND GREATEST(requester_id, addressee_id) = GREATEST(%s::uuid, %s::uuid)"""
    if lock:
        sql += " FOR UPDATE"
    return conn.execute(sql, (a, b, a, b)).fetchone()


@router.post("", status_code=201)
def send(body: ConnectionCreate, me: dict = Depends(current_student),
         conn: Connection = Depends(get_conn)):
    target_id = body.addressee_id
    if target_id == me["id"]:
        raise HTTPException(422, "You cannot connect with yourself")
    target = conn.execute(
        "SELECT id, name, visibility FROM students WHERE id = %s", (target_id,)
    ).fetchone()
    if not target or target["visibility"] == "hidden" or is_blocked(conn, me["id"], target_id):
        raise HTTPException(404, "Student not found")

    settings = get_settings()
    if outbound_requests_today(conn, me["id"]) >= settings.max_invites_per_day:
        raise HTTPException(
            429,
            f"Daily limit reached ({settings.max_invites_per_day} invitations or connection requests per day). Try again tomorrow.",
        )

    existing = _find_pair(conn, me["id"], target_id, lock=True)
    if existing:
        if existing["status"] == "pending":
            raise HTTPException(409, "A connection request is already pending")
        if existing["status"] == "accepted":
            raise HTTPException(409, "You are already connected")
        if existing["status"] == "declined":
            declined_at = existing["responded_at"] or existing["created_at"]
            cooldown = conn.execute(
                "SELECT %s::timestamptz > now() - interval '7 days' AS active",
                (declined_at,),
            ).fetchone()["active"]
            if cooldown:
                raise HTTPException(409, "You can resend this request 7 days after it was declined")
        try:
            row = conn.execute(
                """UPDATE connections
                   SET requester_id = %s, addressee_id = %s, status = 'pending', message = %s,
                       created_at = now(), responded_at = NULL
                   WHERE id = %s
                   RETURNING id, requester_id, addressee_id, status::text AS status, message, created_at""",
                (me["id"], target_id, body.message, existing["id"]),
            ).fetchone()
        except psycopg.errors.UniqueViolation:
            raise HTTPException(409, "A connection request is already pending")
    else:
        try:
            row = conn.execute(
                """INSERT INTO connections (requester_id, addressee_id, message)
                   VALUES (%s, %s, %s)
                   RETURNING id, requester_id, addressee_id, status::text AS status, message, created_at""",
                (me["id"], target_id, body.message),
            ).fetchone()
        except psycopg.errors.UniqueViolation:
            raise HTTPException(409, "A connection request is already pending")

    notify(conn, target_id, "connection_request_received",
           f"{me['name']} sent you a connection request.",
           {"connection_id": str(row["id"]), "student_id": str(me["id"]), "route": "/connections?tab=received"})
    audit(conn, me["id"], "connection_request_sent", {"connection_id": str(row["id"])})
    return row


@router.get("")
def list_connections(
    status: Optional[Literal["pending", "accepted", "declined", "withdrawn"]] = Query(None),
    me: dict = Depends(current_student),
    conn: Connection = Depends(get_conn),
):
    params: list = [me["id"], me["id"], me["id"]]
    query = """SELECT c.id, c.requester_id, c.addressee_id, c.status::text AS status, c.message,
                      c.created_at, c.responded_at,
                      other.id AS other_id, other.name AS other_name, other.college AS other_college
               FROM connections c
               JOIN students other ON other.id = CASE WHEN c.requester_id = %s THEN c.addressee_id
                                                       ELSE c.requester_id END
               WHERE (c.requester_id = %s OR c.addressee_id = %s)
                 AND NOT EXISTS (SELECT 1 FROM blocks b
                                 WHERE (b.blocker_id = c.requester_id AND b.blocked_id = c.addressee_id)
                                    OR (b.blocker_id = c.addressee_id AND b.blocked_id = c.requester_id))"""
    if status:
        query += " AND c.status = %s"
        params.append(status)
    return conn.execute(query + " ORDER BY c.created_at DESC", params).fetchall()


@router.post("/{connection_id}/respond")
def respond(connection_id: UUID, body: ConnectionRespond,
            me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    row = conn.execute("SELECT * FROM connections WHERE id = %s FOR UPDATE", (connection_id,)).fetchone()
    if not row or row["addressee_id"] != me["id"]:
        raise HTTPException(404, "Connection request not found")
    if row["status"] != "pending":
        raise HTTPException(409, f"This request is already {row['status']}")
    if is_blocked(conn, row["requester_id"], row["addressee_id"]):
        raise HTTPException(409, "This request is no longer available")

    status = "accepted" if body.accept else "declined"
    conn.execute(
        "UPDATE connections SET status = %s, responded_at = now() WHERE id = %s",
        (status, connection_id),
    )
    if body.accept:
        notify(conn, row["requester_id"], "connection_request_accepted",
               f"{me['name']} accepted your connection request.",
               {"connection_id": str(connection_id), "student_id": str(me["id"]), "route": "/messages"})
    audit(conn, me["id"], f"connection_request_{status}", {"connection_id": str(connection_id)})
    return {"id": connection_id, "status": status}


@router.post("/{connection_id}/withdraw")
def withdraw(connection_id: UUID, me: dict = Depends(current_student),
             conn: Connection = Depends(get_conn)):
    row = conn.execute("SELECT * FROM connections WHERE id = %s FOR UPDATE", (connection_id,)).fetchone()
    if not row or row["requester_id"] != me["id"]:
        raise HTTPException(404, "Connection request not found")
    if row["status"] != "pending":
        raise HTTPException(409, f"This request is already {row['status']}")
    conn.execute(
        "UPDATE connections SET status = 'withdrawn', responded_at = now() WHERE id = %s",
        (connection_id,),
    )
    audit(conn, me["id"], "connection_request_withdrawn", {"connection_id": str(connection_id)})
    return {"status": "withdrawn"}


@router.delete("/{connection_id}", status_code=204)
def disconnect(connection_id: UUID, me: dict = Depends(current_student),
                conn: Connection = Depends(get_conn)):
    row = conn.execute("SELECT * FROM connections WHERE id = %s FOR UPDATE", (connection_id,)).fetchone()
    if not row or me["id"] not in (row["requester_id"], row["addressee_id"]):
        raise HTTPException(404, "Connection not found")
    if row["status"] != "accepted":
        raise HTTPException(409, "Only an accepted connection can be disconnected")
    conn.execute(
        "UPDATE connections SET status = 'withdrawn', responded_at = now() WHERE id = %s",
        (connection_id,),
    )
    audit(conn, me["id"], "connection_disconnected", {"connection_id": str(connection_id)})

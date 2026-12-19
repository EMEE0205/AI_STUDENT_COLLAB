"""Safety tools: block and report."""
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from psycopg import Connection

from app.auth import current_student
from app.db import get_conn
from app.schemas import BlockIn, ReportIn
from app.services.audit import audit

router = APIRouter(prefix="/api/safety", tags=["safety"])


def _student_exists(conn: Connection, student_id: UUID) -> None:
    if not conn.execute("SELECT 1 FROM students WHERE id = %s", (student_id,)).fetchone():
        raise HTTPException(404, "Student not found")


@router.post("/block", status_code=201)
def block(body: BlockIn, me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    """Blocked students disappear from each other's results and cannot send invitations to each other."""
    if body.student_id == me["id"]:
        raise HTTPException(422, "You cannot block yourself")
    _student_exists(conn, body.student_id)
    conn.execute("INSERT INTO blocks (blocker_id, blocked_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                 (me["id"], body.student_id))
    conn.execute(
        """UPDATE invitations SET status = 'withdrawn', responded_at = now()
           WHERE status = 'pending' AND ((sender_id = %(a)s AND receiver_id = %(b)s)
                                      OR (sender_id = %(b)s AND receiver_id = %(a)s))""",
        {"a": me["id"], "b": body.student_id})
    conn.execute(
        """UPDATE connections SET status = 'withdrawn', responded_at = now()
           WHERE status = 'pending' AND ((requester_id = %(a)s AND addressee_id = %(b)s)
                                      OR (requester_id = %(b)s AND addressee_id = %(a)s))""",
        {"a": me["id"], "b": body.student_id})
    audit(conn, me["id"], "student_blocked", {"student_id": str(body.student_id)})
    return {"blocked": True}


@router.delete("/block/{student_id}", status_code=204)
def unblock(student_id: UUID, me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    conn.execute("DELETE FROM blocks WHERE blocker_id = %s AND blocked_id = %s", (me["id"], student_id))


@router.get("/blocks")
def my_blocks(me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    return conn.execute(
        """SELECT s.id, s.name, b.created_at FROM blocks b JOIN students s ON s.id = b.blocked_id
           WHERE b.blocker_id = %s ORDER BY b.created_at DESC""", (me["id"],)).fetchall()


@router.post("/report", status_code=201)
def report(body: ReportIn, me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    if body.student_id == me["id"]:
        raise HTTPException(422, "You cannot report yourself")
    _student_exists(conn, body.student_id)
    row = conn.execute(
        "INSERT INTO reports (reporter_id, target_id, reason, details) VALUES (%s, %s, %s, %s) RETURNING id",
        (me["id"], body.student_id, body.reason, body.details)).fetchone()
    audit(conn, me["id"], "student_reported", {"student_id": str(body.student_id), "reason": body.reason})
    return {"reported": True, "report_id": row["id"]}

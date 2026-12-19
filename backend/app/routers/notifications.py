"""In-app notifications and notification settings."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg import Connection

from app.auth import current_student
from app.db import get_conn
from app.schemas import NotificationSettingsIn

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("")
def list_notifications(unread_only: bool = False, limit: int = Query(30, ge=1, le=100),
                       me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    sql = "SELECT id, type, message, data, is_read, created_at FROM notifications WHERE student_id = %s"
    if unread_only:
        sql += " AND NOT is_read"
    rows = conn.execute(sql + " ORDER BY created_at DESC LIMIT %s", (me["id"], limit)).fetchall()
    unread = conn.execute("SELECT count(*) AS n FROM notifications WHERE student_id = %s AND NOT is_read",
                          (me["id"],)).fetchone()["n"]
    return {"unread_count": unread, "notifications": rows}


@router.post("/read-all")
def read_all(me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    cur = conn.execute("UPDATE notifications SET is_read = true WHERE student_id = %s AND NOT is_read", (me["id"],))
    return {"marked_read": cur.rowcount}


@router.get("/settings")
def get_settings_route(me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    row = conn.execute("SELECT invites, team_updates, deadlines FROM notification_settings WHERE student_id = %s",
                       (me["id"],)).fetchone()
    return row or {"invites": True, "team_updates": True, "deadlines": True}


@router.put("/settings")
def update_settings(body: NotificationSettingsIn, me: dict = Depends(current_student),
                    conn: Connection = Depends(get_conn)):
    return conn.execute(
        """INSERT INTO notification_settings (student_id, invites, team_updates, deadlines)
           VALUES (%s, %s, %s, %s)
           ON CONFLICT (student_id) DO UPDATE SET invites = EXCLUDED.invites,
               team_updates = EXCLUDED.team_updates, deadlines = EXCLUDED.deadlines
           RETURNING invites, team_updates, deadlines""",
        (me["id"], body.invites, body.team_updates, body.deadlines)).fetchone()


@router.post("/{notification_id}/read")
def mark_read(notification_id: UUID, me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    cur = conn.execute("UPDATE notifications SET is_read = true WHERE id = %s AND student_id = %s",
                       (notification_id, me["id"]))
    if cur.rowcount == 0:
        raise HTTPException(404, "Notification not found")
    return {"read": True}

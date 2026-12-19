"""In-app notifications, respecting each student's notification settings."""
from typing import Optional
from uuid import UUID

from psycopg import Connection
from psycopg.types.json import Jsonb

# which setting switches each notification type on or off
TYPE_TO_SETTING = {
    "invitation_received": "invites",
    "join_request_received": "invites",
    "invitation_accepted": "invites",
    "invitation_declined": "invites",
    "connection_request_received": "invites",
    "connection_request_accepted": "invites",
    "checklist_item_assigned": "team_updates",
    "team_full": "team_updates",
    "member_joined": "team_updates",
    "member_left": "team_updates",
    "deadline_close": "deadlines",
}


def notify(conn: Connection, student_id: UUID, ntype: str, message: str,
           data: Optional[dict] = None) -> bool:
    """Create a notification unless the student switched that kind off. Returns True if created."""
    setting = TYPE_TO_SETTING.get(ntype)
    if setting:
        row = conn.execute(
            f"SELECT {setting} AS enabled FROM notification_settings WHERE student_id = %s",
            (student_id,),
        ).fetchone()
        if row is not None and not row["enabled"]:
            return False
    conn.execute(
        "INSERT INTO notifications (student_id, type, message, data) VALUES (%s, %s, %s, %s)",
        (student_id, ntype, message, Jsonb(data or {})),
    )
    return True

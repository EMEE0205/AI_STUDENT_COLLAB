"""Events used by the event picker (sample events in the prototype)."""
from fastapi import APIRouter, Depends
from psycopg import Connection

from app.db import get_conn
from app.services.data import get_event

router = APIRouter(prefix="/api/events", tags=["events"])

SAMPLE_LABEL = "Sample event for demonstration"


@router.get("")
def list_events(conn: Connection = Depends(get_conn)):
    rows = conn.execute(
        "SELECT id, name, theme, themes, start_date, end_date, registration_deadline, "
        "team_size_min, team_size_max, is_sample FROM events ORDER BY start_date").fetchall()
    for r in rows:
        r["sample_data_label"] = SAMPLE_LABEL if r["is_sample"] else None
    return rows


@router.get("/{event_id}")
def event_detail(event_id: int, conn: Connection = Depends(get_conn)):
    event = get_event(conn, event_id)
    event["sample_data_label"] = SAMPLE_LABEL if event["is_sample"] else None
    event["required_skills"] = conn.execute(
        """SELECT s.id, s.name, r.id AS role_id, r.name AS role
           FROM event_required_skills e JOIN skills s ON s.id = e.skill_id
           JOIN roles r ON r.id = s.role_id WHERE e.event_id = %s ORDER BY r.id, s.name""",
        (event_id,)).fetchall()
    return event

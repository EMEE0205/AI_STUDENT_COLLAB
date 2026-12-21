"""Events and the catalog of roles and skills (static data: cached for a short time)."""
from __future__ import annotations

from typing import Optional

from app.agent import backend as app
from app.agent.models import ToolSpec
from app.agent.tools._common import resolve_event, schema


def list_events(ctx, conn, a):
    rows = conn.execute(
        "SELECT id, name, theme, themes, start_date, end_date, registration_deadline, team_size_min, "
        "team_size_max, is_sample FROM events "
        "WHERE NOT %s OR start_date >= CURRENT_DATE ORDER BY start_date",
        (a.get("upcoming_only", False),)).fetchall()
    for r in rows:
        r["sample_data_label"] = "Sample event for demonstration" if r.pop("is_sample") else None
    return {"events": rows, "count": len(rows), "_summary": f"{len(rows)} events"}


def get_event(ctx, conn, a):
    event = resolve_event(ctx, conn, a.get("event_id"), a.get("event_name"))
    skills = conn.execute(
        """SELECT s.name, r.name AS role FROM event_required_skills e JOIN skills s ON s.id = e.skill_id
           JOIN roles r ON r.id = s.role_id WHERE e.event_id = %s ORDER BY r.id, s.name""", (event["id"],)).fetchall()
    by_role: dict = {}
    for s in skills:
        by_role.setdefault(s["role"], []).append(s["name"])
    return {"event": {k: event[k] for k in ("id", "name", "theme", "themes", "start_date", "end_date",
                                            "registration_deadline", "team_size_min", "team_size_max")},
            "location": None,
            "required_skills_by_role": by_role, "_summary": f"Event: {event['name']}"}


def get_catalog(ctx, conn, a):
    roles = conn.execute("SELECT id, name, description FROM roles ORDER BY id").fetchall()
    skills = conn.execute("SELECT s.id, s.name, r.name AS role, s.is_core FROM skills s JOIN roles r ON r.id = s.role_id "
                          "ORDER BY r.id, s.name").fetchall()
    lv = app.get_settings().level_values
    return {"roles": roles, "skills": skills,
            "levels": [{"level": k, "value": v} for k, v in lv.items()],
            "_summary": f"{len(roles)} roles and {len(skills)} skills"}


EVENT_PROPS = {"event_id": {"type": "integer", "minimum": 1}, "event_name": {"type": "string", "maxLength": 100}}

SPECS = [
    ToolSpec("list_events", "Events with dates, registration deadlines, themes and team sizes. Set upcoming_only "
             "to true when the student asks for upcoming/future events; it excludes events that have already started.",
             schema({"upcoming_only": {"type": "boolean"}}), list_events, label="Looking up events", cacheable=True),
    ToolSpec("get_event", "One event (by id or part of its name) with its stored dates, theme, team sizes and "
                          "required skills for each role. The event database has no location field, so location is unavailable. "
                          "Without arguments it uses the event the student is looking at.",
             schema(EVENT_PROPS), get_event, label="Reading the event"),
    ToolSpec("get_catalog", "The fixed list of roles and skills (with ids) and the meaning of skill levels.",
             schema({}), get_catalog, label="Reading roles and skills", cacheable=True),
]

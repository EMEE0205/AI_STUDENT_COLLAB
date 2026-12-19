"""UI-action tools: open a page for the student. They change the screen only, never the data."""
from __future__ import annotations

from urllib.parse import urlencode

from app.agent import backend as app
from app.agent.errors import ToolError
from app.agent.models import ToolSpec
from app.agent.security.permissions import LABELS, PAGES
from app.agent.tools._common import UUID_ARG, resolve_event, resolve_roles, schema


def navigate(ctx, conn, a):
    page = a["page"]
    if page in PAGES:
        path = PAGES[page]
    elif page == "team":
        team = None
        from app.agent.tools._common import resolve_team
        team = resolve_team(ctx, conn, a.get("team_id"), a.get("team_name"))
        path = f"/teams/{team['id']}"
    elif page == "student":
        row = app.visible_student_or_404(conn, ctx.me["id"], a.get("student_id") or "")
        path = f"/students/{row['id']}"
    elif page == "search_results":
        event = resolve_event(ctx, conn, a.get("event_id"), a.get("event_name"))
        role_ids, _ = resolve_roles(conn, a.get("role_ids"), a.get("role_names"))
        q = {"event": event["id"], "roles": ",".join(map(str, role_ids)), "priority": a.get("priority", "balanced")}
        if a.get("team_id"):
            q["team"] = a["team_id"]
        path = "/recommended?" + urlencode(q)
        page = "recommended"
    else:
        raise ToolError("Unknown page.")
    label = LABELS.get(page, "page")
    return {"opened": label, "path": path,
            "_ui": [{"type": "navigate", "path": path, "label": f"Open {label}"}],
            "_summary": f"Opened the page: {label}"}


SPEC = ToolSpec(
    name="open_page",
    description=("Open a page of the app for the student (this only changes what they see). Pages: home, profile, "
                 "finder, browse, my_teams, new_team, invitations, notifications, team (needs team_id or team_name), "
                 "student (needs student_id), search_results (runs the teammate search for event + roles)."),
    parameters=schema({
        "page": {"type": "string", "enum": ["home", "profile", "finder", "browse", "my_teams", "new_team",
                                            "invitations", "notifications", "team", "student", "search_results"]},
        "team_id": UUID_ARG, "team_name": {"type": "string", "maxLength": 80},
        "student_id": UUID_ARG,
        "event_id": {"type": "integer", "minimum": 1}, "event_name": {"type": "string", "maxLength": 100},
        "role_ids": {"type": "array", "items": {"type": "integer"}, "maxItems": 6},
        "role_names": {"type": "array", "items": {"type": "string", "maxLength": 30}, "maxItems": 6},
        "priority": {"type": "string", "enum": ["balanced", "skill_gaps_first", "best_skill_match",
                                                "weekend_availability"]},
    }, ["page"]),
    handler=navigate, kind="ui", label="Opening the page")

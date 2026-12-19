"""What the agent may open in the app. The list is fixed; the model cannot add routes."""
from __future__ import annotations

import re
from typing import Optional
from uuid import UUID

PAGES = {
    "home": "/", "profile": "/profile", "finder": "/finder", "browse": "/browse",
    "my_teams": "/teams", "new_team": "/teams/new", "invitations": "/invitations",
    "notifications": "/notifications",
}
LABELS = {
    "home": "Home", "profile": "My profile", "finder": "Team Finder", "browse": "Browse students",
    "my_teams": "My teams", "new_team": "Create a team", "invitations": "Invitations",
    "notifications": "Notifications", "team": "Team workspace", "student": "Student profile",
    "recommended": "Team Finder results",
}
_ROUTE = re.compile(r"^/(?:|profile|finder|recommended|browse|teams|teams/new|invitations|notifications|"
                    r"teams/[0-9a-fA-F-]{36}|students/[0-9a-fA-F-]{36})$")


def valid_uuid(value) -> Optional[str]:
    try:
        return str(UUID(str(value)))
    except (ValueError, AttributeError, TypeError):
        return None


def clean_page_context(raw: Optional[dict]) -> dict:
    """The client says where the student is. Keep only what we can validate."""
    out: dict = {}
    if not isinstance(raw, dict):
        return out
    path = str(raw.get("path") or "")[:80]
    if _ROUTE.match(path):
        out["path"] = path
    for key in ("team_id", "student_id"):
        value = valid_uuid(raw.get(key)) if raw.get(key) else None
        if value:
            out[key] = value
    if isinstance(raw.get("event_id"), int) and 0 < raw["event_id"] < 10**9:
        out["event_id"] = raw["event_id"]
    return out

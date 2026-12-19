"""Helpers shared by the tools: resolving names to ids safely, and small schema builders."""
from __future__ import annotations

from typing import Optional

from app.agent import backend as app
from app.agent.errors import ToolError

UUID_ARG = {"type": "string", "format": "uuid"}


def schema(props: dict, required: Optional[list] = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def resolve_event(ctx, conn, event_id: Optional[int] = None, event_name: Optional[str] = None) -> dict:
    """An event by id, by (part of) its name, or from where the student is in the app."""
    if event_id is None and event_name:
        rows = conn.execute("SELECT id, name FROM events WHERE name ILIKE %s ORDER BY start_date",
                            (f"%{event_name}%",)).fetchall()
        if len(rows) == 1:
            event_id = rows[0]["id"]
        elif not rows:
            raise ToolError(f"No event matches '{event_name}'. Use list_events to see the events.")
        else:
            names = ", ".join(r["name"] for r in rows[:5])
            raise ToolError(f"More than one event matches '{event_name}': {names}. Ask which one.")
    if event_id is None:
        event_id = ctx.page.get("event_id")
    if event_id is None and ctx.page.get("team_id"):
        row = conn.execute("SELECT event_id FROM teams WHERE id = %s", (ctx.page["team_id"],)).fetchone()
        event_id = row["event_id"] if row else None
    if event_id is None:
        mine = conn.execute("SELECT DISTINCT event_id FROM team_members WHERE student_id = %s", (ctx.me["id"],)).fetchall()
        if len(mine) == 1:
            event_id = mine[0]["event_id"]
    if event_id is None:
        raise ToolError("Which event? Call list_events, or ask the student which event they mean.")
    return app.get_event(conn, event_id)


def resolve_roles(conn, role_ids: Optional[list], role_names: Optional[list]) -> tuple[list[int], "app.Taxonomy"]:
    tax = app.load_taxonomy(conn)
    ids = list(role_ids or [])
    for name in role_names or []:
        wanted = name.strip().lower()
        match = [rid for rid, rname in tax.role_names.items()
                 if rname.lower() == wanted or wanted in rname.lower().replace("/", " ").split()
                 or wanted.replace(" ", "") == rname.lower().replace("/", "").replace(" ", "")]
        if not match:
            raise ToolError(f"No role is called '{name}'. Roles: {', '.join(tax.role_names.values())}.")
        ids.append(match[0])
    if not ids:
        raise ToolError("Which roles? Give role_ids or role_names (for example Backend, Presenter).")
    return app.validate_role_ids(tax, ids), tax


def resolve_team(ctx, conn, team_id: Optional[str] = None, team_name: Optional[str] = None) -> dict:
    """One of MY teams (a student can only act on teams they belong to)."""
    me = ctx.me["id"]
    if team_id is None and team_name:
        rows = conn.execute(
            """SELECT t.id FROM teams t JOIN team_members tm ON tm.team_id = t.id
               WHERE tm.student_id = %s AND t.name ILIKE %s""", (me, f"%{team_name}%")).fetchall()
        if len(rows) != 1:
            raise ToolError("I could not tell which of your teams you mean. Use my_teams and pick one."
                            if rows else f"None of your teams is called '{team_name}'.")
        team_id = str(rows[0]["id"])
    if team_id is None:
        team_id = ctx.page.get("team_id")
    if team_id is None:
        rows = conn.execute("SELECT team_id FROM team_members WHERE student_id = %s", (me,)).fetchall()
        if len(rows) == 1:
            team_id = str(rows[0]["team_id"])
        elif not rows:
            raise ToolError("You are not in a team yet.", "no_team")
        else:
            raise ToolError("You are in more than one team. Ask which team the student means (use my_teams).")
    team = app.get_team(conn, team_id)
    app.require_member(conn, team["id"], me)          # not a member -> "Team not found", no leak
    return team


def resolve_student(ctx, conn, student_id: Optional[str] = None, student_name: Optional[str] = None) -> dict:
    """Another student the logged-in student is allowed to see. Same rules as the web pages."""
    me = ctx.me["id"]
    if student_id:
        return app.visible_student_or_404(conn, me, student_id)
    if not student_name:
        raise ToolError("Which student? Give student_id (from a search) or student_name.")
    rows = conn.execute(
        "SELECT * FROM students WHERE name ILIKE %s AND id <> %s AND (email_verified OR is_sample) LIMIT 20",
        (f"%{student_name}%", me)).fetchall()
    visible = []
    for r in rows:
        if app.is_blocked(conn, me, r["id"]):
            continue
        if r["visibility"] == "hidden" and not app.is_connected(conn, me, r["id"]):
            continue
        visible.append(r)
    exact = [r for r in visible if r["name"].lower() == student_name.strip().lower()]
    pick = exact or visible
    if len(pick) == 1:
        return pick[0]
    if not pick:
        raise ToolError(f"I could not find a student called '{student_name}' that you can see.", "not_found")
    names = ", ".join(r["name"] for r in pick[:5])
    raise ToolError(f"More than one student matches '{student_name}': {names}. Ask which one.")


def my_candidate(conn, me: dict):
    return app.load_candidates(conn, [me["id"]])[str(me["id"])]

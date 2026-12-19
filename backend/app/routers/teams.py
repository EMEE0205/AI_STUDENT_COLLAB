"""Teams, skill gaps and the simple collaboration workspace (tasks and links)."""
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from psycopg import Connection

from app.auth import current_student
from app.config import get_settings
from app.db import get_conn
from app.schemas import LinkCreate, NeededRolesUpdate, TaskCreate, TaskUpdate, TeamCreate
from app.services.audit import audit
from app.services.data import get_event, load_taxonomy, validate_role_ids
from app.services.notify import notify
from app.services.teams import (
    get_team, member_count, record_activity, refresh_status, require_lead, require_member, team_detail, team_gaps,
    touch,
)

router = APIRouter(prefix="/api/teams", tags=["teams"])


@router.post("", status_code=201)
def create_team(body: TeamCreate, me: dict = Depends(current_student),
                conn: Connection = Depends(get_conn)):
    tax = load_taxonomy(conn)
    get_event(conn, body.event_id)
    needed = validate_role_ids(tax, body.needed_role_ids)
    my_role = body.my_role_id
    if my_role is None:
        pref = conn.execute(
            "SELECT role_id FROM student_preferred_roles WHERE student_id = %s ORDER BY role_id LIMIT 1",
            (me["id"],)).fetchone()
        my_role = pref["role_id"] if pref else None
    elif my_role not in tax.role_names:
        raise HTTPException(422, f"Unknown role id {my_role}")
    try:
        team = conn.execute(
            "INSERT INTO teams (event_id, name, goal, max_size, created_by) VALUES (%s, %s, %s, %s, %s) RETURNING id",
            (body.event_id, body.name.strip(), body.goal, body.max_size, me["id"])).fetchone()
        conn.execute(
            "INSERT INTO team_members (team_id, event_id, student_id, role_id, is_lead) VALUES (%s, %s, %s, %s, true)",
            (team["id"], body.event_id, me["id"], my_role))
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "You are already in a team for this event")
    for role_id in needed:
        conn.execute("INSERT INTO team_needed_roles (team_id, role_id) VALUES (%s, %s)", (team["id"], role_id))
    audit(conn, me["id"], "team_created", {"team_id": str(team["id"]), "event_id": body.event_id})
    record_activity(conn, team["id"], me["id"], "team_created", f"Created team “{body.name.strip()}”.",
                    "team", team["id"])
    return team_detail(conn, team["id"], get_settings())


@router.get("/mine")
def my_teams(me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    rows = conn.execute(
        """SELECT t.id FROM teams t JOIN team_members tm ON tm.team_id = t.id
           WHERE tm.student_id = %s ORDER BY t.created_at DESC""", (me["id"],)).fetchall()
    settings = get_settings()
    out = []
    for r in rows:
        d = team_detail(conn, r["id"], settings)
        out.append({"team": d["team"], "skill_gap_summary": d["skill_gap"]["summary"],
                    "missing_roles": d["skill_gap"]["missing_roles"]})
    return out


@router.get("/{team_id}")
def get_team_detail(team_id: UUID, me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    require_member(conn, team_id, me["id"])
    touch(conn, team_id, me["id"])
    return team_detail(conn, team_id, get_settings())


@router.get("/{team_id}/gaps")
def gaps(team_id: UUID, me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    require_member(conn, team_id, me["id"])
    return team_gaps(conn, team_id, get_settings())


@router.put("/{team_id}/needed-roles")
def set_needed_roles(team_id: UUID, body: NeededRolesUpdate, me: dict = Depends(current_student),
                     conn: Connection = Depends(get_conn)):
    require_lead(conn, team_id, me["id"])
    roles = validate_role_ids(load_taxonomy(conn), body.role_ids)
    conn.execute("DELETE FROM team_needed_roles WHERE team_id = %s", (team_id,))
    for role_id in roles:
        conn.execute("INSERT INTO team_needed_roles (team_id, role_id) VALUES (%s, %s)", (team_id, role_id))
    record_activity(conn, team_id, me["id"], "needed_roles_updated", "Updated the roles the team needs.", "team", team_id)
    touch(conn, team_id, me["id"])
    return team_gaps(conn, team_id, get_settings())


@router.post("/{team_id}/open-slot")
def open_slot(team_id: UUID, me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    """Allow one more member (up to 10)."""
    require_lead(conn, team_id, me["id"])
    team = get_team(conn, team_id, lock=True)
    if team["max_size"] >= 10:
        raise HTTPException(422, "A team can have at most 10 members")
    conn.execute("UPDATE teams SET max_size = max_size + 1 WHERE id = %s", (team_id,))
    refresh_status(conn, team_id)
    record_activity(conn, team_id, me["id"], "extra_seat_opened", "Opened one more team seat.", "team", team_id)
    touch(conn, team_id, me["id"])
    return team_detail(conn, team_id, get_settings())


@router.post("/{team_id}/leave")
def leave_team(team_id: UUID, me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    """Leave a team. The slot reopens; if the lead leaves, the longest-standing member becomes lead."""
    membership = require_member(conn, team_id, me["id"])
    team = get_team(conn, team_id, lock=True)
    others = conn.execute(
        "SELECT student_id FROM team_members WHERE team_id = %s AND student_id <> %s ORDER BY joined_at",
        (team_id, me["id"])).fetchall()
    conn.execute("DELETE FROM team_members WHERE team_id = %s AND student_id = %s", (team_id, me["id"]))
    audit(conn, me["id"], "team_left", {"team_id": str(team_id)})
    record_activity(conn, team_id, me["id"], "member_left", f"{me['name']} left “{team['name']}”.", "team", team_id)
    if not others:                         # last member: the team no longer exists
        conn.execute("DELETE FROM teams WHERE id = %s", (team_id,))
        return {"left": True, "team_deleted": True}
    if membership["is_lead"]:
        conn.execute("UPDATE team_members SET is_lead = true WHERE team_id = %s AND student_id = %s",
                     (team_id, others[0]["student_id"]))
    refresh_status(conn, team_id)
    for o in others:
        notify(conn, o["student_id"], "member_left", f"{me['name']} left {team['name']}. A slot is open again.",
               {"team_id": str(team_id)})
    return {"left": True, "team_deleted": False}


# ---------------------------------------------------------------- workspace: tasks
@router.post("/{team_id}/tasks", status_code=201)
def add_task(team_id: UUID, body: TaskCreate, me: dict = Depends(current_student),
             conn: Connection = Depends(get_conn)):
    require_member(conn, team_id, me["id"])
    if body.owner_id:
        require_member(conn, team_id, body.owner_id)     # owner must be a teammate
    row = conn.execute(
        "INSERT INTO team_tasks (team_id, title, owner_id) VALUES (%s, %s, %s) "
        "RETURNING id, title, status::text AS status, owner_id",
        (team_id, body.title.strip(), body.owner_id)).fetchone()
    record_activity(conn, team_id, me["id"], "task_created", f"Added task “{row['title']}”.", "task", row["id"])
    touch(conn, team_id, me["id"])
    return row


@router.patch("/{team_id}/tasks/{task_id}")
def update_task(team_id: UUID, task_id: UUID, body: TaskUpdate, me: dict = Depends(current_student),
                conn: Connection = Depends(get_conn)):
    require_member(conn, team_id, me["id"])
    task = conn.execute("SELECT * FROM team_tasks WHERE id = %s AND team_id = %s", (task_id, team_id)).fetchone()
    if not task:
        raise HTTPException(404, "Task not found")
    title = body.title.strip() if body.title else task["title"]
    status = body.status or task["status"]
    owner = task["owner_id"]
    if body.clear_owner:
        owner = None
    elif body.owner_id:
        require_member(conn, team_id, body.owner_id)
        owner = body.owner_id
    row = conn.execute(
        "UPDATE team_tasks SET title = %s, status = %s, owner_id = %s WHERE id = %s "
        "RETURNING id, title, status::text AS status, owner_id",
        (title, status, owner, task_id)).fetchone()
    record_activity(conn, team_id, me["id"], "task_updated", f"Updated task “{title}”.", "task", task_id)
    touch(conn, team_id, me["id"])
    return row


@router.delete("/{team_id}/tasks/{task_id}", status_code=204)
def delete_task(team_id: UUID, task_id: UUID, me: dict = Depends(current_student),
                conn: Connection = Depends(get_conn)):
    require_member(conn, team_id, me["id"])
    task = conn.execute("SELECT title FROM team_tasks WHERE id = %s AND team_id = %s",
                        (task_id, team_id)).fetchone()
    conn.execute("DELETE FROM team_tasks WHERE id = %s AND team_id = %s", (task_id, team_id))
    if task:
        record_activity(conn, team_id, me["id"], "task_deleted", f"Deleted task “{task['title']}”.", "task", task_id)
    touch(conn, team_id, me["id"])


# ---------------------------------------------------------------- workspace: links
@router.post("/{team_id}/links", status_code=201)
def add_link(team_id: UUID, body: LinkCreate, me: dict = Depends(current_student),
             conn: Connection = Depends(get_conn)):
    """Links to tools the team already uses (WhatsApp, Drive, GitHub). TeamUp does not host chat or files."""
    require_member(conn, team_id, me["id"])
    row = conn.execute(
        "INSERT INTO team_links (team_id, label, url) VALUES (%s, %s, %s) RETURNING id, label, url",
        (team_id, body.label.strip(), body.url)).fetchone()
    record_activity(conn, team_id, me["id"], "link_added", f"Added the “{row['label']}” link.", "link", row["id"])
    touch(conn, team_id, me["id"])
    return row


@router.delete("/{team_id}/links/{link_id}", status_code=204)
def delete_link(team_id: UUID, link_id: UUID, me: dict = Depends(current_student),
                conn: Connection = Depends(get_conn)):
    require_member(conn, team_id, me["id"])
    link = conn.execute("SELECT label FROM team_links WHERE id = %s AND team_id = %s",
                        (link_id, team_id)).fetchone()
    conn.execute("DELETE FROM team_links WHERE id = %s AND team_id = %s", (link_id, team_id))
    if link:
        record_activity(conn, team_id, me["id"], "link_deleted", f"Removed the “{link['label']}” link.", "link", link_id)
    touch(conn, team_id, me["id"])

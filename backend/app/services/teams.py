"""Team helpers: membership checks, skill gaps, team detail."""
from typing import Optional
from uuid import UUID

from fastapi import HTTPException
from psycopg import Connection

from app.config import Settings
from app.services.audit import audit
from app.services import scoring as sc
from app.services.data import (
    coverage_from_candidates, load_candidates, load_taxonomy, required_skills_by_role,
)


def get_team(conn: Connection, team_id: UUID, lock: bool = False) -> dict:
    sql = ("SELECT t.*, e.name AS event_name FROM teams t JOIN events e ON e.id = t.event_id "
           "WHERE t.id = %s")
    if lock:
        sql += " FOR UPDATE OF t"
    row = conn.execute(sql, (team_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Team not found")
    return row


def require_member(conn: Connection, team_id: UUID, student_id: UUID) -> dict:
    row = conn.execute(
        "SELECT * FROM team_members WHERE team_id = %s AND student_id = %s", (team_id, student_id)
    ).fetchone()
    if not row:
        raise HTTPException(404, "Team not found")   # same answer for non-members: no information leak
    return row
def require_lead(conn: Connection, team_id: UUID, student_id: UUID) -> dict:
    row = require_member(conn, team_id, student_id)
    if not row["is_lead"]:
        raise HTTPException(403, "Only the team lead can do this")
    return row


def member_count(conn: Connection, team_id: UUID) -> int:
    return conn.execute("SELECT count(*) AS n FROM team_members WHERE team_id = %s", (team_id,)).fetchone()["n"]


def refresh_status(conn: Connection, team_id: UUID) -> str:
    """Set the team to 'full' or 'open' from its member count (closed teams stay closed)."""
    team = get_team(conn, team_id)
    if team["status"] == "closed":
        return "closed"
    status = "full" if member_count(conn, team_id) >= team["max_size"] else "open"
    conn.execute("UPDATE teams SET status = %s WHERE id = %s", (status, team_id))
    return status


def touch(conn: Connection, team_id: UUID, student_id: UUID) -> None:
    conn.execute(
        "UPDATE team_members SET last_active_at = now() WHERE team_id = %s AND student_id = %s",
        (team_id, student_id),
    )


def record_activity(conn: Connection, team_id: UUID, actor_id: UUID, action: str,
                    summary: str, entity_type: str, entity_id: Optional[UUID] = None) -> None:
    conn.execute(
        """INSERT INTO team_activity (team_id, actor_id, action, summary, entity_type, entity_id)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (team_id, actor_id, action, summary, entity_type, entity_id),
    )
    audit(conn, actor_id, f"team_{action}", {"team_id": str(team_id), "entity_id": str(entity_id) if entity_id else None})


def team_gaps(conn: Connection, team_id: UUID, settings: Settings) -> dict:
    """What the team still lacks: roles nobody fills and skills below intermediate level."""
    tax = load_taxonomy(conn)
    lv = settings.level_values
    team = get_team(conn, team_id)
    members = conn.execute(
        "SELECT student_id, role_id FROM team_members WHERE team_id = %s", (team_id,)
    ).fetchall()
    needed = [r["role_id"] for r in conn.execute(
        "SELECT role_id FROM team_needed_roles WHERE team_id = %s ORDER BY role_id", (team_id,))]
    people = load_candidates(conn, [m["student_id"] for m in members])
    coverage = coverage_from_candidates(people.values(), lv)
    filled_roles = {m["role_id"] for m in members if m["role_id"]}
    required = required_skills_by_role(conn, tax, team["event_id"], needed) if needed else {}

    roles_out = []
    for role_id in needed:
        skills_out = []
        for s in required[role_id]:
            best = coverage.get(s, 0.0)
            status = "covered" if best >= sc.COVERED_THRESHOLD else ("weak" if best > 0 else "missing")
            holders = [p.name for p in people.values() if s in p.skills]
            skills_out.append({"skill": tax.skill_names[s], "best_value": best,
                               "status": status, "held_by": holders})
        roles_out.append({
            "role": tax.role_names[role_id],
            "filled": role_id in filled_roles,
            "skills": skills_out,
        })
    missing_roles = [r["role"] for r in roles_out if not r["filled"]]
    weak = [s["skill"] for r in roles_out for s in r["skills"] if s["status"] != "covered"]
    n = member_count(conn, team_id)
    return {
        "team_id": team_id,
        "slots": {"filled": n, "max": team["max_size"], "open": max(team["max_size"] - n, 0)},
        "missing_roles": missing_roles,
        "weak_or_missing_skills": weak,
        "roles": roles_out,
        "summary": ("Missing: " + ", ".join(missing_roles)) if missing_roles else "All needed roles are filled.",
    }


def team_detail(conn: Connection, team_id: UUID, settings: Settings) -> dict:
    team = get_team(conn, team_id)
    members = conn.execute(
        """SELECT tm.student_id, tm.is_lead, tm.joined_at, tm.last_active_at, r.name AS role,
                  s.name, s.college, s.email, s.phone, s.email_verified, s.is_sample
           FROM team_members tm JOIN students s ON s.id = tm.student_id
           LEFT JOIN roles r ON r.id = tm.role_id
           WHERE tm.team_id = %s ORDER BY tm.joined_at""", (team_id,)).fetchall()
    needed = conn.execute(
        """SELECT r.id, r.name FROM team_needed_roles n JOIN roles r ON r.id = n.role_id
           WHERE n.team_id = %s ORDER BY r.id""", (team_id,)).fetchall()
    tasks = conn.execute(
        """SELECT t.id, t.title, t.status::text AS status, t.owner_id, s.name AS owner_name
           FROM team_tasks t LEFT JOIN students s ON s.id = t.owner_id
           WHERE t.team_id = %s ORDER BY t.created_at""", (team_id,)).fetchall()
    links = conn.execute(
        "SELECT id, label, url FROM team_links WHERE team_id = %s ORDER BY created_at", (team_id,)).fetchall()
    team_chat = conn.execute(
        "SELECT id FROM conversations WHERE kind = 'team' AND team_id = %s", (team_id,)
    ).fetchone()
    gaps = team_gaps(conn, team_id, settings)
    return {
        "team": {
            "id": team["id"], "name": team["name"], "goal": team["goal"],
            "event_id": team["event_id"], "event_name": team["event_name"],
            "status": team["status"], "max_size": team["max_size"],
            "slots_filled": len(members), "slots_open": max(team["max_size"] - len(members), 0),
        },
        # teammates are connected, so contact details are shared inside the team
        "members": [
            {"student_id": m["student_id"], "name": m["name"], "college": m["college"],
             "role": m["role"], "is_lead": m["is_lead"], "verified": m["email_verified"],
             "last_active_at": m["last_active_at"],
             "contact": {"email": m["email"], "phone": m["phone"]}}
            for m in members
        ],
        "needed_roles": needed,
        "skill_gap": gaps,
        "tasks": tasks,
        "links": links,
        "team_chat_id": team_chat["id"] if team_chat else None,
    }

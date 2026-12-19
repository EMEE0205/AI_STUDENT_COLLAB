"""Profile building: public cards, own profile, completeness, privacy rules."""
from typing import Iterable, Optional
from uuid import UUID

from fastapi import HTTPException
from psycopg import Connection

from app.schemas import ProfileIn
from app.services.data import Taxonomy, validate_role_ids, validate_skill_ids

SAMPLE_LABEL = "Sample data for demonstration"


def is_connected(conn: Connection, a: UUID, b: UUID) -> bool:
    """True if the students share a team or have an accepted invitation/connection."""
    row = conn.execute(
        """SELECT 1 FROM team_members x
              JOIN team_members y ON x.team_id = y.team_id
              WHERE x.student_id = %(a)s AND y.student_id = %(b)s
           UNION ALL
           SELECT 1 FROM invitations
              WHERE status = 'accepted'
                AND ((sender_id = %(a)s AND receiver_id = %(b)s)
                  OR (sender_id = %(b)s AND receiver_id = %(a)s))
           UNION ALL
           SELECT 1 FROM connections
              WHERE status = 'accepted'
                AND ((requester_id = %(a)s AND addressee_id = %(b)s)
                  OR (requester_id = %(b)s AND addressee_id = %(a)s))
           LIMIT 1""",
        {"a": a, "b": b},
    ).fetchone()
    return row is not None


def is_blocked(conn: Connection, a: UUID, b: UUID) -> bool:
    """True if either student has blocked the other."""
    return conn.execute(
        """SELECT 1 FROM blocks
           WHERE (blocker_id = %(a)s AND blocked_id = %(b)s)
              OR (blocker_id = %(b)s AND blocked_id = %(a)s) LIMIT 1""",
        {"a": a, "b": b},
    ).fetchone() is not None


def connection_details(conn: Connection, viewer: UUID, ids: list[UUID]) -> dict[str, dict]:
    """Return each target's explicit connection state and record id from the viewer's perspective."""
    if not ids:
        return {}
    rows = conn.execute(
        """SELECT id, requester_id, addressee_id, status::text AS status FROM connections
           WHERE (requester_id = %s AND addressee_id = ANY(%s::uuid[]))
              OR (addressee_id = %s AND requester_id = ANY(%s::uuid[]))""",
        (viewer, ids, viewer, ids),
    ).fetchall()
    result: dict[str, dict] = {}
    for row in rows:
        other = row["addressee_id"] if row["requester_id"] == viewer else row["requester_id"]
        if row["status"] == "accepted":
            state = "connected"
        elif row["status"] == "pending":
            state = "pending_sent" if row["requester_id"] == viewer else "pending_received"
        else:
            state = "none"
        result[str(other)] = {"status": state, "id": row["id"]}
    return result


def connection_statuses(conn: Connection, viewer: UUID, ids: list[UUID]) -> dict[str, str]:
    """Return each target's explicit connection state from the viewer's perspective."""
    return {student_id: details["status"] for student_id, details in connection_details(conn, viewer, ids).items()}


def public_cards(conn: Connection, ids: list[UUID], viewer: Optional[UUID] = None) -> list[dict]:
    """Public profile cards (no phone, no e-mail), in the same order as ids."""
    if not ids:
        return []
    states = connection_details(conn, viewer, ids) if viewer else {}
    students = {
        r["id"]: r
        for r in conn.execute(
            """SELECT s.id, s.name, s.college, s.bio, s.email_verified, s.is_sample,
                      s.projects_count, s.competitions_count, s.updated_at,
                      COALESCE(p.interests, '{}') AS interests,
                      COALESCE(p.weekdays, false) AS weekdays,
                      COALESCE(p.weekends, false) AS weekends,
                      COALESCE(p.hours_per_week, 0) AS hours_per_week
               FROM students s LEFT JOIN student_preferences p ON p.student_id = s.id
               WHERE s.id = ANY(%s::uuid[])""", (ids,))
    }
    skills: dict[UUID, list] = {i: [] for i in ids}
    for r in conn.execute(
        """SELECT ss.student_id, k.id AS skill_id, k.name AS skill, ro.name AS role,
                  ss.level::text AS level, ss.proof_link
           FROM student_skills ss JOIN skills k ON k.id = ss.skill_id
           JOIN roles ro ON ro.id = k.role_id
           WHERE ss.student_id = ANY(%s::uuid[]) ORDER BY ro.id, k.name""", (ids,)
    ):
        skills[r["student_id"]].append({
            "skill_id": r["skill_id"], "skill": r["skill"], "role": r["role"],
            "level": r["level"], "proof_link": r["proof_link"],
        })
    roles: dict[UUID, list] = {i: [] for i in ids}
    for r in conn.execute(
        """SELECT pr.student_id, ro.id, ro.name FROM student_preferred_roles pr
           JOIN roles ro ON ro.id = pr.role_id WHERE pr.student_id = ANY(%s::uuid[]) ORDER BY ro.id""",
        (ids,),
    ):
        roles[r["student_id"]].append({"id": r["id"], "name": r["name"]})

    cards = []
    for sid in ids:
        s = students.get(sid)
        if not s:
            continue
        cards.append({
            "id": s["id"],
            "connection_status": states.get(str(sid), {}).get("status", "none"),
            "connection_id": states.get(str(sid), {}).get("id"),
            "name": s["name"],
            "college": s["college"],
            "bio": s["bio"],
            "verified": s["email_verified"],
            "sample_data_label": SAMPLE_LABEL if s["is_sample"] else None,
            "skills": skills[sid],
            "preferred_roles": roles[sid],
            "interests": list(s["interests"]),
            "availability": {"weekdays": s["weekdays"], "weekends": s["weekends"],
                             "hours_per_week": s["hours_per_week"]},
            "projects_count": s["projects_count"],
            "competitions_count": s["competitions_count"],
            "last_updated": s["updated_at"],
        })
    return cards


def completeness(profile: dict) -> dict:
    """Profile completeness bar (0-100) and what is still missing."""
    parts = [
        ("Name and college", 20, True),
        ("At least one skill", 20, bool(profile["skills"])),
        ("Preferred roles", 15, bool(profile["preferred_roles"])),
        ("Availability", 15, profile["availability"]["hours_per_week"] > 0
            or profile["availability"]["weekdays"] or profile["availability"]["weekends"]),
        ("Interests", 10, bool(profile["interests"])),
        ("A proof link on at least one skill", 10, any(s["proof_link"] for s in profile["skills"])),
        ("Short bio", 5, bool(profile.get("bio"))),
        ("Projects or competitions", 5, profile["projects_count"] + profile["competitions_count"] > 0),
    ]
    return {
        "percent": sum(points for _, points, ok in parts if ok),
        "missing": [label for label, _, ok in parts if not ok],
    }


def own_profile(conn: Connection, student: dict) -> dict:
    card = public_cards(conn, [student["id"]], viewer=student["id"])[0]
    card["email"] = student["email"]
    card["phone"] = student["phone"]
    card["visibility"] = student["visibility"]
    card["completeness"] = completeness(card)
    return card


def replace_profile_children(conn: Connection, tax: Taxonomy, student_id: UUID, body: ProfileIn) -> None:
    """Replace skills, preferred roles and preferences with what the student submitted."""
    validate_skill_ids(tax, [s.skill_id for s in body.skills])
    role_ids = validate_role_ids(tax, body.preferred_role_ids)

    conn.execute("DELETE FROM student_skills WHERE student_id = %s", (student_id,))
    for s in body.skills:
        conn.execute(
            "INSERT INTO student_skills (student_id, skill_id, level, proof_link) VALUES (%s, %s, %s, %s)",
            (student_id, s.skill_id, s.level, s.proof_link),
        )
    conn.execute("DELETE FROM student_preferred_roles WHERE student_id = %s", (student_id,))
    for role_id in role_ids:
        conn.execute(
            "INSERT INTO student_preferred_roles (student_id, role_id) VALUES (%s, %s)",
            (student_id, role_id),
        )
    conn.execute(
        """INSERT INTO student_preferences (student_id, interests, weekdays, weekends, hours_per_week)
           VALUES (%s, %s, %s, %s, %s)
           ON CONFLICT (student_id) DO UPDATE SET interests = EXCLUDED.interests,
               weekdays = EXCLUDED.weekdays, weekends = EXCLUDED.weekends,
               hours_per_week = EXCLUDED.hours_per_week""",
        (student_id, body.interests, body.weekdays, body.weekends, body.hours_per_week),
    )


def visible_student_or_404(conn: Connection, viewer: UUID, target: UUID) -> dict:
    """Fetch another student's row if the viewer is allowed to see them, else 404."""
    row = conn.execute("SELECT * FROM students WHERE id = %s", (target,)).fetchone()
    if not row or (target != viewer and is_blocked(conn, viewer, target)):
        raise HTTPException(404, "Student not found")
    if target != viewer and row["visibility"] == "hidden" and not is_connected(conn, viewer, target):
        raise HTTPException(404, "Student not found")
    return row

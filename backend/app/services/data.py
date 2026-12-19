"""Database loaders that turn rows into the objects the scoring engine uses."""
from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable
from uuid import UUID

from fastapi import HTTPException
from psycopg import Connection

from app.services.scoring import Candidate


@dataclass
class Taxonomy:
    role_names: dict[int, str]
    skill_names: dict[int, str]
    skill_role: dict[int, int]
    core_by_role: dict[int, list[int]]


def load_taxonomy(conn: Connection) -> Taxonomy:
    roles = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM roles ORDER BY id")}
    skills = conn.execute("SELECT id, name, role_id, is_core FROM skills ORDER BY id").fetchall()
    core = defaultdict(list)
    for s in skills:
        if s["is_core"]:
            core[s["role_id"]].append(s["id"])
    return Taxonomy(
        role_names=roles,
        skill_names={s["id"]: s["name"] for s in skills},
        skill_role={s["id"]: s["role_id"] for s in skills},
        core_by_role=dict(core),
    )


def validate_role_ids(tax: Taxonomy, role_ids: Iterable[int]) -> list[int]:
    """Check the ids exist; return them without duplicates, keeping the order."""
    out: list[int] = []
    for r in role_ids:
        if r not in tax.role_names:
            raise HTTPException(422, f"Unknown role id {r}")
        if r not in out:
            out.append(r)
    return out


def validate_skill_ids(tax: Taxonomy, skill_ids: Iterable[int]) -> list[int]:
    out: list[int] = []
    for s in skill_ids:
        if s not in tax.skill_names:
            raise HTTPException(422, f"Unknown skill id {s}")
        if s not in out:
            out.append(s)
    return out


def load_candidates(conn: Connection, ids: list[UUID]) -> dict[str, Candidate]:
    """Load skills, preferences and experience for many students with 3 queries."""
    if not ids:
        return {}
    rows = conn.execute(
        """SELECT s.id::text AS id, s.name, s.college, s.projects_count, s.competitions_count,
                  COALESCE(p.interests, '{}') AS interests,
                  COALESCE(p.weekdays, false) AS weekdays,
                  COALESCE(p.weekends, false) AS weekends,
                  COALESCE(p.hours_per_week, 0) AS hours
           FROM students s
           LEFT JOIN student_preferences p ON p.student_id = s.id
           WHERE s.id = ANY(%s::uuid[])""",
        (ids,),
    ).fetchall()
    cands = {
        r["id"]: Candidate(
            id=r["id"], name=r["name"], college=r["college"], skills={}, proof={},
            preferred_role_ids=set(), interests={i.lower() for i in r["interests"]},
            weekdays=r["weekdays"], weekends=r["weekends"], hours_per_week=r["hours"],
            projects=r["projects_count"], competitions=r["competitions_count"],
        )
        for r in rows
    }
    for r in conn.execute(
        """SELECT student_id::text AS sid, skill_id, level::text AS level, proof_link
           FROM student_skills WHERE student_id = ANY(%s::uuid[])""", (ids,)
    ):
        c = cands[r["sid"]]
        c.skills[r["skill_id"]] = r["level"]
        c.proof[r["skill_id"]] = bool(r["proof_link"])
    for r in conn.execute(
        "SELECT student_id::text AS sid, role_id FROM student_preferred_roles "
        "WHERE student_id = ANY(%s::uuid[])", (ids,)
    ):
        cands[r["sid"]].preferred_role_ids.add(r["role_id"])
    return cands


def required_skills_by_role(conn: Connection, tax: Taxonomy, event_id: int,
                            role_ids: list[int]) -> dict[int, list[int]]:
    """Skills the event requires for each role. If the event lists none for a role,
    that role's 'core' skills are used instead."""
    by_role: dict[int, list[int]] = {r: [] for r in role_ids}
    rows = conn.execute(
        """SELECT s.id, s.role_id FROM event_required_skills e
           JOIN skills s ON s.id = e.skill_id
           WHERE e.event_id = %s AND s.role_id = ANY(%s) ORDER BY s.id""",
        (event_id, role_ids),
    ).fetchall()
    for r in rows:
        by_role[r["role_id"]].append(r["id"])
    for role_id in role_ids:
        if not by_role[role_id]:
            by_role[role_id] = list(tax.core_by_role.get(role_id, []))
    return by_role


def coverage_from_candidates(members: Iterable[Candidate], lv: dict[str, float]) -> dict[int, float]:
    """Best level value per skill across a group of students."""
    cov: dict[int, float] = {}
    for m in members:
        for skill_id, level in m.skills.items():
            cov[skill_id] = max(cov.get(skill_id, 0.0), lv[level])
    return cov


def get_event(conn: Connection, event_id: int) -> dict:
    row = conn.execute("SELECT * FROM events WHERE id = %s", (event_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Event not found")
    return row

"""AI matching: ranked teammates with reasons, and skill-percentage calculations."""
from fastapi import APIRouter, Depends, HTTPException
from psycopg import Connection

from app.auth import current_student
from app.config import get_settings
from app.db import get_conn
from app.schemas import MatchRequest, SkillMatchRequest
from app.services import scoring as sc
from app.services.audit import audit
from app.services.data import (
    get_event, load_candidates, load_taxonomy, required_skills_by_role, validate_role_ids,
    validate_skill_ids,
)
from app.services.matching import run_matching
from app.services.profiles import is_blocked, is_connected

router = APIRouter(prefix="/api/matching", tags=["matching"])


@router.get("/weights")
def weights():
    """The proposed weights and the priority presets (all add up to 1)."""
    settings = get_settings()
    base = settings.base_weights
    return {
        "note": "Weights are proposed design choices, to be tuned with test data.",
        "labels": sc.COMPONENT_LABELS,
        "level_values": settings.level_values,
        "presets": {p: {k: round(v, 4) for k, v in sc.weights_for(p, base).items()}
                    for p in sc.PRIORITY_TARGETS},
    }


@router.post("/run")
def run(body: MatchRequest, me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    """Find and rank teammates for an event and the roles still needed."""
    result = run_matching(conn, me, body, get_settings())
    audit(conn, me["id"], "matching_run", {
        "event_id": body.event_id, "roles": body.needed_role_ids,
        "priority": body.priority, "returned": result["funnel"]["returned"]})
    return result


@router.post("/skill-match")
def skill_match(body: SkillMatchRequest, me: dict = Depends(current_student),
                conn: Connection = Depends(get_conn)):
    """Skill percentages for one or more students (including me) with step-by-step calculation."""
    settings = get_settings()
    tax = load_taxonomy(conn)
    if body.skill_ids:
        skill_ids = validate_skill_ids(tax, body.skill_ids)
    else:
        get_event(conn, body.event_id)
        role_ids = validate_role_ids(tax, body.role_ids)
        by_role = required_skills_by_role(conn, tax, body.event_id, role_ids)
        skill_ids = [s for r in role_ids for s in by_role[r]]
    if not skill_ids:
        raise HTTPException(422, "No required skills found")

    ids = list(dict.fromkeys(body.student_ids))
    for sid in ids:                       # same privacy rules as everywhere else
        if sid == me["id"]:
            continue
        row = conn.execute("SELECT visibility FROM students WHERE id = %s", (sid,)).fetchone()
        if (not row or is_blocked(conn, me["id"], sid)
                or (row["visibility"] == "hidden" and not is_connected(conn, me["id"], sid))):
            raise HTTPException(404, "Student not found")
    people = load_candidates(conn, ids)
    ordered = [people[str(i)] for i in ids]
    return sc.skill_match_report(ordered, skill_ids, tax.skill_names, settings.level_values)

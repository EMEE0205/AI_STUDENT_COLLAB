"""Matching, scores, skill percentages and role suggestions.

All numbers come from the app's own scoring engine (app/services/scoring.py). The agent never ranks,
re-ranks or calculates a score itself: it asks the engine, then explains what the engine returned.
"""
from __future__ import annotations

from app.agent import backend as app
from app.agent.errors import ToolError
from app.agent.models import ToolSpec
from app.agent.tools._common import (
    UUID_ARG, my_candidate, resolve_event, resolve_roles, resolve_student, resolve_team, schema,
)

PRIORITY = {"type": "string", "enum": ["balanced", "skill_gaps_first", "best_skill_match", "weekend_availability"]}
ROLE_PROPS = {
    "role_ids": {"type": "array", "items": {"type": "integer", "minimum": 1}, "maxItems": 6},
    "role_names": {"type": "array", "items": {"type": "string", "maxLength": 30}, "maxItems": 6},
}
EVENT_PROPS = {"event_id": {"type": "integer", "minimum": 1}, "event_name": {"type": "string", "maxLength": 100}}


def _trace(result: dict) -> dict:
    """Add the check that makes a score traceable: the parts add up to the total."""
    parts = result["breakdown"]
    total = round(sum(p["contribution"] for p in parts.values()) * 100, 1)
    calc = " + ".join(f"{p['weight']:g} x {p['score']:g}" for p in parts.values())
    result["calculation_check"] = {
        "formula": f"({calc}) x 100",
        "recomputed_total": total,
        "matches_reported_score": abs(total - result["match_score"]) <= 0.15,
    }
    return result


def _team_for(ctx, conn, event_id, team_id):
    """A team of mine for this event (to search as a team), or None when searching alone."""
    if team_id:
        team = resolve_team(ctx, conn, team_id)
        return team["id"] if team["event_id"] == event_id else None
    row = conn.execute("SELECT team_id FROM team_members WHERE student_id = %s AND event_id = %s",
                       (ctx.me["id"], event_id)).fetchone()
    return row["team_id"] if row else None


def _run(ctx, conn, a, limit):
    event = resolve_event(ctx, conn, a.get("event_id"), a.get("event_name"))
    role_ids, _ = resolve_roles(conn, a.get("role_ids"), a.get("role_names"))
    team_id = _team_for(ctx, conn, event["id"], a.get("team_id"))
    req = app.MatchRequest(event_id=event["id"], needed_role_ids=role_ids, team_id=team_id,
                           priority=a.get("priority", "balanced"), limit=limit)
    return event, role_ids, app.run_matching(conn, ctx.me, req, ctx.settings)


def find_teammates(ctx, conn, a):
    limit = a.get("limit", 5)
    event, role_ids, res = _run(ctx, conn, a, limit)
    results = [_trace(r) for r in res["results"]]
    out = {
        "event": res["event"], "needed_roles": res["needed_roles"], "required_skills": res["required_skills"],
        "priority": res["priority"], "weights": res["weights"], "funnel": res["funnel"],
        "ranked_results": [{
            "rank": r["rank"], "student_id": r["student_id"], "name": r["name"], "college": r["college"],
            "assigned_role": r["assigned_role"], "match_score": r["match_score"], "breakdown": r["breakdown"],
            "matched_skills": r["matched_skills"], "missing_skills": r["missing_skills"],
            "reasons": r["reasons"], "cautions": r["cautions"], "already_invited": r["already_invited"],
            "verified": r["verified"], "sample_data_label": r["sample_data_label"],
            "calculation_check": r["calculation_check"]} for r in results],
        "not_found": res["not_found"],
        "ranking_note": "The order is the app's own ranking. Do not re-rank.",
        "_caveats": [res["disclaimer"]],
        "_summary": (f"{len(results)} ranked candidates for {event['name']} "
                     f"(searched live; {res['funnel']['visible_and_eligible']} eligible students)"),
    }
    if res["not_found"]:
        nf = res["not_found"]
        out["not_found_four_parts"] = {
            "1_what_was_searched": nf["searched"], "2_why_nothing_matched": nf["reasons"],
            "3_alternatives": nf["alternatives"], "4_next_steps": nf["next_steps"]}
    return out


def explain_match(ctx, conn, a):
    event, role_ids, res = _run(ctx, conn, {**a, "limit": 30}, 30)
    key = (a.get("student_id") or "").lower()
    name = (a.get("student_name") or "").strip().lower()
    hit = next((r for r in res["results"]
                if (key and r["student_id"].lower() == key) or (name and name in r["name"].lower())), None)
    if not hit:
        return {"found": False,
                "message": "That student is not among the eligible matches for this event and these roles "
                           "(they may be unavailable, already in a team, or not a fit for the roles).",
                "funnel": res["funnel"], "not_found": res["not_found"],
                "_summary": f"Checked {res['funnel']['relevant_to_needed_roles']} eligible students"}
    hit = _trace(hit)
    return {"found": True, "event": res["event"], "priority": res["priority"], "weights": res["weights"],
            "match": {k: hit[k] for k in ("rank", "student_id", "name", "assigned_role", "match_score", "breakdown",
                                          "matched_skills", "missing_skills", "reasons", "cautions",
                                          "calculation_check")},
            "_caveats": [res["disclaimer"]],
            "_summary": f"Score breakdown for {hit['name']} (calculated live by the scoring engine)"}


def skill_percentage(ctx, conn, a):
    """Skill percentages with the step-by-step calculation, for me and/or other students I may see."""
    tax = app.load_taxonomy(conn)
    ids = [ctx.me["id"]] if a.get("include_me", True) else []
    for sid in a.get("student_ids", []):
        ids.append(resolve_student(ctx, conn, sid)["id"])
    for nm in a.get("student_names", []):
        ids.append(resolve_student(ctx, conn, None, nm)["id"])
    ids = list(dict.fromkeys(ids))
    if not ids:
        raise ToolError("Which students? Use include_me, student_ids or student_names.")
    body = {"student_ids": ids}
    if a.get("skill_ids"):
        body["skill_ids"] = a["skill_ids"]
    else:
        event = resolve_event(ctx, conn, a.get("event_id"), a.get("event_name"))
        role_ids, _ = resolve_roles(conn, a.get("role_ids"), a.get("role_names"))
        body.update(event_id=event["id"], role_ids=role_ids)
    report = app.matching_router.skill_match(app.SkillMatchRequest(**body), ctx.me, conn)
    g = report["group"]
    report["counts"] = {"required_skills": len(report["required_skills"]),
                        "weak_or_missing": len(g["weak_skills"]), "missing": len(g["missing_skills"])}
    caveat = report.pop("caveat")
    report["_caveats"] = [caveat]
    report["_summary"] = f"Skill percentages for {len(ids)} student(s) against {len(report['required_skills'])} skills"
    return report


def suggest_roles(ctx, conn, a):
    """Which role fits me best for an event: my skill % for each role's required skills (deterministic)."""
    event = resolve_event(ctx, conn, a.get("event_id"), a.get("event_name"))
    tax = app.load_taxonomy(conn)
    role_ids = list(tax.role_names)
    by_role = app.required_skills_by_role(conn, tax, event["id"], role_ids)
    me = my_candidate(conn, ctx.me)
    lv = app.get_settings().level_values
    rows = []
    for rid in role_ids:
        req = by_role[rid]
        if not req:
            continue
        rep = app.scoring.skill_match_report([me], req, tax.skill_names, lv)
        rows.append({"role": tax.role_names[rid], "my_skill_percent": rep["per_student"][0]["skill_percent"],
                     "calculation": rep["per_student"][0]["calculation"],
                     "i_prefer_this_role": rid in me.preferred_role_ids})
    rows.sort(key=lambda r: (-r["my_skill_percent"], r["role"]))
    return {"event": event["name"], "roles_by_my_skill_percent": rows,
            "_caveats": ["Levels are self-declared. This ranks roles by your skills only; interest and "
                         "availability are not part of it."],
            "_summary": f"Your skill % for {len(rows)} roles at {event['name']}"}


SPECS = [
    ToolSpec(
        "find_teammates",
        "Search and rank teammates for an event and the roles still needed. Filters run first, then the app's "
        "scoring engine ranks. Returns each candidate's score breakdown, reasons and cautions. If nothing matches "
        "it returns four parts: what was searched, why nothing matched, alternatives, next steps. Use role_names "
        "or role_ids. If the student has a team for the event it is used automatically.",
        schema({**EVENT_PROPS, **ROLE_PROPS, "priority": PRIORITY, "team_id": UUID_ARG,
                "limit": {"type": "integer", "minimum": 1, "maximum": 10}}),
        find_teammates, label="Searching teammates"),
    ToolSpec(
        "explain_match",
        "Explain why one specific student scored what they scored for an event and roles: the six components, "
        "weights and a recomputed total that proves the parts add up.",
        schema({**EVENT_PROPS, **ROLE_PROPS, "priority": PRIORITY, "team_id": UUID_ARG, "student_id": UUID_ARG,
                "student_name": {"type": "string", "maxLength": 100}}),
        explain_match, label="Checking the score"),
    ToolSpec(
        "skill_percentage",
        "Skill percentages with a step-by-step calculation for the student and/or other students, against the skills "
        "required for event + roles (or explicit skill_ids): each person's %, team coverage %, overlap %, "
        "complementarity %, weak and missing skills.",
        schema({**EVENT_PROPS, **ROLE_PROPS, "include_me": {"type": "boolean"},
                "student_ids": {"type": "array", "items": UUID_ARG, "maxItems": 9},
                "student_names": {"type": "array", "items": {"type": "string", "maxLength": 100}, "maxItems": 9},
                "skill_ids": {"type": "array", "items": {"type": "integer"}, "maxItems": 30}}),
        skill_percentage, label="Calculating skill percentages"),
    ToolSpec(
        "suggest_roles",
        "Suggest which role suits the student best for an event, ranked by the student's own skill % for each role.",
        schema(EVENT_PROPS), suggest_roles, label="Comparing roles"),
]

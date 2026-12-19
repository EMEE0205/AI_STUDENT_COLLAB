"""Matching pipeline: hard filters -> scoring -> ranking -> grouping -> not-found reasoning.

Steps
1. Hard filters (SQL): not me, profile visible, verified, not blocked, not already in a team for this event.
2. Hard filter (Python): availability overlap.
3. Relevance: the student must fit at least one needed role (preferred role or role skills).
4. Score each remaining student with app.services.scoring (weights add up to 1).
5. Rank, group by role, attach reasons and cautions.
If nothing is found, explain what was searched, why nothing matched, and what to try next.
"""
from typing import Optional
from uuid import UUID

from fastapi import HTTPException
from psycopg import Connection

from app.config import Settings
from app.schemas import MatchRequest
from app.services import scoring as sc
from app.services.data import (
    coverage_from_candidates, get_event, load_candidates, load_taxonomy,
    required_skills_by_role, validate_role_ids,
)
from app.services.profiles import SAMPLE_LABEL, connection_details

DISCLAIMER = ("The score is a compatibility guide built from self-declared profile data. "
              "It cannot measure communication or commitment. Talk to the teammate before deciding.")


def run_matching(conn: Connection, me: dict, req: MatchRequest, settings: Settings) -> dict:
    tax = load_taxonomy(conn)
    lv = settings.level_values
    event = get_event(conn, req.event_id)
    role_ids = validate_role_ids(tax, req.needed_role_ids)

    # ---- the team (or just the requester) that is searching
    member_ids: list[UUID] = [me["id"]]
    if req.team_id:
        team = conn.execute("SELECT id, event_id FROM teams WHERE id = %s", (req.team_id,)).fetchone()
        if not team:
            raise HTTPException(404, "Team not found")
        if team["event_id"] != req.event_id:
            raise HTTPException(422, "This team belongs to a different event")
        members = conn.execute("SELECT student_id FROM team_members WHERE team_id = %s", (req.team_id,)).fetchall()
        member_ids = [m["student_id"] for m in members]
        if me["id"] not in member_ids:
            raise HTTPException(403, "Only team members can search for teammates")

    people = load_candidates(conn, member_ids)
    coverage = coverage_from_candidates(people.values(), lv)
    required = required_skills_by_role(conn, tax, req.event_id, role_ids)

    my = people[str(me["id"])]
    ctx = sc.Context(
        needed_role_ids=role_ids,
        required_by_role=required,
        skill_names=tax.skill_names,
        skill_role=tax.skill_role,
        role_names=tax.role_names,
        event_themes={t.lower() for t in event["themes"]},
        team_coverage=coverage,
        req_weekdays=my.weekdays,
        req_weekends=my.weekends,
        req_hours=my.hours_per_week,
    )
    if req.priority == "weekend_availability":      # "same weekend availability" is a strict choice
        ctx.req_weekdays, ctx.req_weekends = False, True

    weights = sc.weights_for(req.priority, settings.base_weights)
    sc.check_weights(weights)

    # ---- step 1: hard filters in SQL
    rows = conn.execute(
        """SELECT s.id FROM students s
           WHERE s.id <> %(me)s
             AND s.visibility <> 'hidden'
             AND (s.email_verified OR s.is_sample)
             AND NOT EXISTS (SELECT 1 FROM blocks b
                             WHERE (b.blocker_id = %(me)s AND b.blocked_id = s.id)
                                OR (b.blocker_id = s.id AND b.blocked_id = %(me)s))
             AND NOT EXISTS (SELECT 1 FROM team_members tm
                             WHERE tm.student_id = s.id AND tm.event_id = %(event)s)""",
        {"me": me["id"], "event": req.event_id},
    ).fetchall()
    pool_ids = [r["id"] for r in rows]
    candidates = load_candidates(conn, pool_ids)

    # ---- steps 2 and 3: availability filter, then relevance
    after_availability, relevant = [], []
    failed_availability_but_relevant = []
    for cand in candidates.values():
        role = sc.assign_role(cand, ctx, lv)
        overlap = sc.has_availability_overlap(cand, ctx)
        if overlap:
            after_availability.append(cand)
        if role is None:
            continue
        if overlap:
            relevant.append((cand, role))
        else:
            failed_availability_but_relevant.append((cand, role))

    # ---- step 4: score
    results = [sc.compute_match(c, ctx, weights, lv, role) for c, role in relevant]
    results.sort(key=lambda r: (-r["match_score"], r["name"]))
    top = results[: req.limit]

    pending = set()
    if req.team_id and top:
        pending = {
            str(r["receiver_id"]) for r in conn.execute(
                "SELECT receiver_id FROM invitations WHERE team_id = %s AND sender_id = %s "
                "AND kind = 'invite' AND status = 'pending'", (req.team_id, me["id"]))
        }
    meta = {
        str(r["id"]): r for r in conn.execute(
            "SELECT id, email_verified, is_sample FROM students WHERE id = ANY(%s::uuid[])",
            ([UUID(r["student_id"]) for r in top],))
    }
    states = connection_details(conn, me["id"], [UUID(r["student_id"]) for r in top])
    for rank, r in enumerate(top, start=1):
        m = meta[r["student_id"]]
        r["rank"] = rank
        r["verified"] = m["email_verified"]
        r["sample_data_label"] = SAMPLE_LABEL if m["is_sample"] else None
        r["already_invited"] = r["student_id"] in pending
        connection = states.get(r["student_id"], {})
        r["connection_status"] = connection.get("status", "none")
        r["connection_id"] = connection.get("id")

    grouped: dict[str, list[str]] = {tax.role_names[rid]: [] for rid in role_ids}
    for r in top:
        grouped[r["assigned_role"]].append(r["student_id"])

    response = {
        "event": {"id": event["id"], "name": event["name"], "themes": list(event["themes"])},
        "needed_roles": [{"id": rid, "name": tax.role_names[rid]} for rid in role_ids],
        "required_skills": {
            tax.role_names[rid]: [tax.skill_names[s] for s in required[rid]] for rid in role_ids
        },
        "priority": req.priority,
        "weights": {k: round(v, 4) for k, v in weights.items()},
        "searcher_availability": {"weekdays": ctx.req_weekdays, "weekends": ctx.req_weekends,
                                  "hours_per_week": ctx.req_hours},
        "team_coverage_before": {tax.skill_names[s]: v for s, v in sorted(coverage.items())},
        "funnel": {
            "visible_and_eligible": len(candidates),
            "after_availability_filter": len(after_availability),
            "relevant_to_needed_roles": len(relevant),
            "returned": len(top),
        },
        "results": top,
        "grouped_by_role": grouped,
        "not_found": None,
        "disclaimer": DISCLAIMER,
    }
    if not top:
        response["not_found"] = explain_not_found(
            event, role_ids, tax, ctx, req, candidates, after_availability,
            failed_availability_but_relevant, weights, lv)
    return response


def explain_not_found(event, role_ids, tax, ctx, req: MatchRequest, candidates, after_availability,
                      failed_availability, weights, lv) -> dict:
    """Perfect reasoning when nothing matched: what was searched, why, alternatives, next steps.

    Only counts of visible, eligible students are mentioned. The number of hidden or blocked
    profiles is never revealed.
    """
    days = " and ".join(sc.requester_days(ctx)) or "any days"
    searched = {
        "event": event["name"],
        "roles": [tax.role_names[r] for r in role_ids],
        "availability": f"{days}, {ctx.req_hours} h/week" if ctx.req_hours else days,
        "priority": req.priority,
        "filters": ["profile visible and verified", "not blocked", "not already in a team for this event",
                    "shares your availability", "fits at least one needed role"],
    }

    reasons = []
    if not candidates:
        reasons.append("No visible, verified students are currently available for this event. "
                       "Some profiles may be private or already in a team.")
    elif not after_availability:
        reasons.append(f"{len(candidates)} students are visible for this event, but none share your "
                       f"availability ({days}).")
    else:
        reasons.append(f"{len(after_availability)} students share your availability, but none have a "
                       f"preferred role or skills in: {', '.join(searched['roles'])}.")

    alternatives = []
    if failed_availability:
        scored = []
        relaxed_ctx = sc.Context(**{**ctx.__dict__, "req_weekdays": False, "req_weekends": False, "req_hours": 0})
        for cand, role in failed_availability:
            r = sc.compute_match(cand, relaxed_ctx, weights, lv, role)
            scored.append((r["match_score"], cand, r))
        scored.sort(key=lambda x: (-x[0], x[1].name))
        names = [
            {"student_id": c.id, "name": c.name, "college": c.college, "role": r["assigned_role"],
             "available": sorted(sc.candidate_days(c)),
             "hours_per_week": c.hours_per_week}
            for _, c, r in scored[:3]
        ]
        alternatives.append({
            "idea": "Relax the availability requirement",
            "detail": f"{len(failed_availability)} student(s) fit the roles but are free on different days.",
            "examples": names,
        })
    alternatives.append({"idea": "Choose fewer or different roles",
                         "detail": "Search for one role at a time to see who is available for each."})

    return {
        "searched": searched,
        "reasons": reasons,
        "alternatives": alternatives,
        "next_steps": [
            "Relax your availability or priority and search again.",
            "Share an invite link so friends can join and create profiles.",
            "Browse all students with GET /api/students and invite someone manually.",
        ],
    }

"""ACE TeamUp scoring engine (pure functions - no database, no AI model).

Every number and every reason produced here comes from arithmetic on profile data,
so it can be traced and explained. An AI agent should call these results as tools and
only *explain* them; it must never invent or change the numbers.

Match Score = ws*Skill + wg*SkillGapFill + wr*Role + wa*Availability + wi*Interest + we*Experience
All component scores are on a 0..1 scale and all weights add up to 1.
The weights and level values are PROPOSED DESIGN CHOICES, to be tuned with test data.
"""
from dataclasses import dataclass, field
from typing import Optional

COMPONENTS = ("skill", "gap", "role", "availability", "interest", "experience")
COMPONENT_LABELS = {
    "skill": "Skill Match",
    "gap": "Skill Gap Fill",
    "role": "Role Match",
    "availability": "Availability",
    "interest": "Interest",
    "experience": "Experience",
}

# A skill counts as "covered well" at intermediate level or above.
COVERED_THRESHOLD = 0.7

# "Priority" choices raise one factor to a target weight and scale the others down.
PRIORITY_TARGETS = {
    "balanced": None,
    "skill_gaps_first": ("gap", 0.35),
    "best_skill_match": ("skill", 0.35),
    "weekend_availability": ("availability", 0.30),
}


# --------------------------------------------------------------------------- data
@dataclass
class Candidate:
    id: str
    name: str
    college: str
    skills: dict[int, str]                    # skill_id -> level (self-declared)
    proof: dict[int, bool] = field(default_factory=dict)   # skill_id -> has proof link
    preferred_role_ids: set[int] = field(default_factory=set)
    interests: set[str] = field(default_factory=set)
    weekdays: bool = False
    weekends: bool = False
    hours_per_week: int = 0
    projects: int = 0
    competitions: int = 0


@dataclass
class Context:
    needed_role_ids: list[int]
    required_by_role: dict[int, list[int]]    # role_id -> required skill ids for that role
    skill_names: dict[int, str]
    skill_role: dict[int, int]                # skill_id -> role_id
    role_names: dict[int, str]
    event_themes: set[str]
    team_coverage: dict[int, float]           # skill_id -> best level value already in the team
    req_weekdays: bool = False
    req_weekends: bool = False
    req_hours: int = 0


# ----------------------------------------------------------------------- weights
def weights_for(priority: str, base: dict[str, float]) -> dict[str, float]:
    """Return the weights for a priority choice. Always adds up to 1."""
    if priority not in PRIORITY_TARGETS:
        raise ValueError(f"Unknown priority '{priority}'")
    target = PRIORITY_TARGETS[priority]
    if target is None:
        return dict(base)
    key, value = target
    others_total = sum(v for k, v in base.items() if k != key)
    scale = (1.0 - value) / others_total
    out = {k: (value if k == key else v * scale) for k, v in base.items()}
    return out


def check_weights(weights: dict[str, float]) -> None:
    if set(weights) != set(COMPONENTS):
        raise ValueError("Weights must define: " + ", ".join(COMPONENTS))
    if abs(sum(weights.values()) - 1.0) > 1e-9:
        raise ValueError("Weights must add up to 1.0")


# --------------------------------------------------------------------- utilities
def level_label(level: str) -> str:
    return level.capitalize()


def _names(ids, ctx: Context) -> list[str]:
    return [ctx.skill_names[i] for i in ids]


def _skills_with_levels(ids: list[int], cand: Candidate, ctx: Context) -> str:
    return ", ".join(f"{ctx.skill_names[i]} ({level_label(cand.skills[i])})" for i in ids)


# --------------------------------------------------------------- role assignment
def assign_role(cand: Candidate, ctx: Context, lv: dict[str, float]) -> Optional[int]:
    """The needed role this candidate would fill best, or None if not relevant.

    Preferred role wins; otherwise the role where the candidate has the strongest skills.
    """
    best_role, best_fit = None, 0.0
    for role_id in ctx.needed_role_ids:
        fit = 0.0
        if role_id in cand.preferred_role_ids:
            fit += 1000.0
        fit += sum(
            lv[level]
            for skill_id, level in cand.skills.items()
            if ctx.skill_role.get(skill_id) == role_id
        )
        if fit > best_fit:
            best_role, best_fit = role_id, fit
    return best_role


# -------------------------------------------------------------- component scores
def skill_match(cand: Candidate, req_skills: list[int], lv: dict[str, float]):
    """Average level value over the required skills (0 for a skill the student lacks)."""
    if not req_skills:
        return 0.0, {"matched": [], "missing": []}
    values = [lv[cand.skills[s]] if s in cand.skills else 0.0 for s in req_skills]
    matched = [s for s in req_skills if s in cand.skills]
    missing = [s for s in req_skills if s not in cand.skills]
    return sum(values) / len(req_skills), {"matched": matched, "missing": missing}


def gap_fill(cand: Candidate, req_skills: list[int], ctx: Context, lv: dict[str, float]):
    """How much of the team's *missing* skill the candidate covers (0..1).

    need(s) = 1 - best level already in the team; fill(s) = min(candidate level, need(s)).
    A second ML student on a team that already has ML adds nothing here.
    """
    needs = {s: 1.0 - ctx.team_coverage.get(s, 0.0) for s in req_skills}
    total_need = sum(needs.values())
    fills = []
    for s in req_skills:
        cand_val = lv[cand.skills[s]] if s in cand.skills else 0.0
        amount = min(cand_val, needs[s])
        if amount > 1e-9:
            fills.append({"skill_id": s, "fill": amount, "need": needs[s]})
    if total_need <= 1e-9:
        return 0.0, {"fills": [], "total_need": 0.0, "team_covers_all": True}
    score = sum(f["fill"] for f in fills) / total_need
    fills.sort(key=lambda f: f["fill"], reverse=True)
    return min(1.0, score), {"fills": fills, "total_need": total_need, "team_covers_all": False}


def role_match(cand: Candidate, assigned_role: int, ctx: Context):
    if assigned_role in cand.preferred_role_ids:
        return 1.0, {"basis": "preferred_role"}
    if any(ctx.skill_role.get(s) == assigned_role for s in cand.skills):
        return 0.5, {"basis": "skills_only"}
    return 0.0, {"basis": "none"}


def candidate_days(cand: Candidate) -> set[str]:
    days = set()
    if cand.weekdays:
        days.add("weekdays")
    if cand.weekends:
        days.add("weekends")
    return days


def requester_days(ctx: Context) -> set[str]:
    days = set()
    if ctx.req_weekdays:
        days.add("weekdays")
    if ctx.req_weekends:
        days.add("weekends")
    return days


def has_availability_overlap(cand: Candidate, ctx: Context) -> bool:
    """Hard filter. If the requester gave no days, the candidate only needs to list some."""
    cand_days = candidate_days(cand)
    req_days = requester_days(ctx)
    if not req_days:
        return bool(cand_days)
    return bool(cand_days & req_days)


def availability_match(cand: Candidate, ctx: Context):
    cand_days = candidate_days(cand)
    req_days = requester_days(ctx)
    day_score = len(cand_days & req_days) / len(req_days) if req_days else 1.0
    hours_score = (
        min(cand.hours_per_week, ctx.req_hours) / ctx.req_hours if ctx.req_hours > 0 else 1.0
    )
    score = 0.6 * day_score + 0.4 * hours_score
    return score, {
        "day_score": day_score,
        "hours_score": hours_score,
        "candidate_days": sorted(cand_days),
        "common_days": sorted(cand_days & req_days) if req_days else sorted(cand_days),
        "candidate_hours": cand.hours_per_week,
        "requester_hours": ctx.req_hours,
    }


def interest_match(cand: Candidate, ctx: Context):
    """Share of the event's theme tags the student is interested in. Neutral 0.5 if none listed."""
    if not ctx.event_themes:
        return 0.5, {"shared": [], "neutral": True}
    shared = sorted(cand.interests & ctx.event_themes)
    return min(1.0, len(shared) / len(ctx.event_themes)), {"shared": shared, "neutral": False}


def experience_match(cand: Candidate):
    """Past projects and competitions (small weight; capped at 1)."""
    score = min(1.0, 0.2 * cand.projects + 0.3 * cand.competitions)
    return score, {"projects": cand.projects, "competitions": cand.competitions}


# ------------------------------------------------------------------ full scoring
def compute_match(cand: Candidate, ctx: Context, weights: dict[str, float],
                  lv: dict[str, float], assigned_role: int) -> dict:
    """Score one candidate for the role they would fill. Returns every number used."""
    req_skills = ctx.required_by_role.get(assigned_role, [])

    s_skill, d_skill = skill_match(cand, req_skills, lv)
    s_gap, d_gap = gap_fill(cand, req_skills, ctx, lv)
    s_role, d_role = role_match(cand, assigned_role, ctx)
    s_avail, d_avail = availability_match(cand, ctx)
    s_int, d_int = interest_match(cand, ctx)
    s_exp, d_exp = experience_match(cand)

    scores = {
        "skill": s_skill, "gap": s_gap, "role": s_role,
        "availability": s_avail, "interest": s_int, "experience": s_exp,
    }
    breakdown = {
        key: {
            "label": COMPONENT_LABELS[key],
            "score": round(scores[key], 4),
            "weight": round(weights[key], 4),
            "contribution": round(scores[key] * weights[key], 4),
        }
        for key in COMPONENTS
    }
    total = sum(scores[k] * weights[k] for k in COMPONENTS)
    details = {"skill": d_skill, "gap": d_gap, "role": d_role,
               "availability": d_avail, "interest": d_int, "experience": d_exp}
    reasons, cautions = build_reasons(cand, ctx, assigned_role, req_skills, details, lv)
    return {
        "student_id": cand.id,
        "name": cand.name,
        "college": cand.college,
        "assigned_role_id": assigned_role,
        "assigned_role": ctx.role_names[assigned_role],
        "match_score": round(total * 100, 1),
        "breakdown": breakdown,
        "matched_skills": [
            {"skill": ctx.skill_names[s], "level": cand.skills[s]} for s in details["skill"]["matched"]
        ],
        "missing_skills": _names(details["skill"]["missing"], ctx),
        "reasons": reasons,
        "cautions": cautions,
    }


# --------------------------------------------------------------------- reasons
def build_reasons(cand: Candidate, ctx: Context, assigned_role: int, req_skills: list[int],
                  d: dict, lv: dict[str, float]):
    """Reasons come only from the numbers above, so they can be traced and verified."""
    reasons: list[str] = []
    cautions: list[str] = []
    role_name = ctx.role_names[assigned_role]

    fills = [f["skill_id"] for f in d["gap"]["fills"][:3]]
    if fills:
        reasons.append(f"Fills your team's missing {role_name} skills: "
                       f"{_skills_with_levels(fills, cand, ctx)}.")

    if d["role"]["basis"] == "preferred_role":
        reasons.append(f"Prefers the {role_name} role your team needs.")

    strong = [s for s in d["skill"]["matched"]
              if lv[cand.skills[s]] >= COVERED_THRESHOLD and s not in fills][:3]
    if strong:
        reasons.append(f"Knows other required skills: {_skills_with_levels(strong, cand, ctx)}.")

    av = d["availability"]
    if av["common_days"]:
        days = " and ".join(av["common_days"])
        reasons.append(f"Available on {days}, about {av['candidate_hours']} h/week.")

    if d["interest"]["shared"]:
        reasons.append("Interested in: " + ", ".join(d["interest"]["shared"]) + " (matches this event).")

    ex = d["experience"]
    if ex["projects"] or ex["competitions"]:
        reasons.append(f"Has {ex['projects']} project(s) and {ex['competitions']} competition(s).")

    # ---- cautions
    beginner = [s for s in d["skill"]["matched"] if cand.skills[s] == "beginner"][:3]
    if beginner:
        cautions.append("Beginner level in: " + ", ".join(_names(beginner, ctx)) + ".")

    missing = d["skill"]["missing"][:3]
    if missing:
        cautions.append("No declared skill in: " + ", ".join(_names(missing, ctx)) + ".")

    if d["gap"]["team_covers_all"]:
        cautions.append(f"Your team already covers the required {role_name} skills; "
                        "this person adds little new.")

    if ctx.req_hours > 0 and cand.hours_per_week < ctx.req_hours:
        cautions.append(f"Limited time: {cand.hours_per_week} h/week vs your {ctx.req_hours} h/week.")

    req_days = requester_days(ctx)
    if req_days and av["day_score"] < 1.0:
        cautions.append("Available only on " + " and ".join(av["candidate_days"]) + ".")

    no_proof = [s for s in d["skill"]["matched"] if not cand.proof.get(s)][:2]
    if no_proof:
        cautions.append("No proof link added for: " + ", ".join(_names(no_proof, ctx)) + ".")

    return reasons, cautions


# ---------------------------------------------- skill percentage report (agent tool)
def skill_match_report(students: list[Candidate], required_skill_ids: list[int],
                       skill_names: dict[int, str], lv: dict[str, float]) -> dict:
    """Skill percentages for one or more students against a list of required skills.

    skill %          = average level value over the required skills x 100
    team coverage %  = average of the BEST level per required skill across the students x 100
    overlap %        = required skills held by 2+ students / required skills held by 1+ students
    complementarity %= required skills held by exactly 1 student / required skills held by 1+
    """
    if not required_skill_ids:
        raise ValueError("At least one required skill is needed")
    n_req = len(required_skill_ids)

    per_student = []
    for cand in students:
        rows = []
        for s in required_skill_ids:
            level = cand.skills.get(s)
            value = lv[level] if level else 0.0
            rows.append({"skill": skill_names[s], "level": level, "value": value})
        pct = sum(r["value"] for r in rows) / n_req * 100
        steps = " + ".join(f"{r['skill']} {r['value']:g}" for r in rows)
        per_student.append({
            "student_id": cand.id,
            "name": cand.name,
            "skill_percent": round(pct, 1),
            "skills": rows,
            "calculation": f"({steps}) / {n_req} x 100 = {pct:.1f}%",
        })

    team_rows, holders_count = [], {}
    for s in required_skill_ids:
        best, holders = 0.0, []
        for cand in students:
            level = cand.skills.get(s)
            if level:
                holders.append(cand.name)
                best = max(best, lv[level])
        holders_count[s] = len(holders)
        team_rows.append({"skill": skill_names[s], "best_value": best, "held_by": holders})
    coverage = sum(r["best_value"] for r in team_rows) / n_req * 100
    held = [s for s in required_skill_ids if holders_count[s] >= 1]
    overlap = (sum(1 for s in held if holders_count[s] >= 2) / len(held) * 100) if held else 0.0
    complementarity = (sum(1 for s in held if holders_count[s] == 1) / len(held) * 100) if held else 0.0

    weak = [r["skill"] for r in team_rows if r["best_value"] < COVERED_THRESHOLD]
    missing = [r["skill"] for r in team_rows if r["best_value"] == 0.0]
    steps = " + ".join(f"{r['skill']} {r['best_value']:g}" for r in team_rows)
    return {
        "required_skills": [skill_names[s] for s in required_skill_ids],
        "level_values": lv,
        "per_student": per_student,
        "group": {
            "team_coverage_percent": round(coverage, 1),
            "overlap_percent": round(overlap, 1),
            "complementarity_percent": round(complementarity, 1),
            "coverage_calculation": f"({steps}) / {n_req} x 100 = {coverage:.1f}%",
            "by_skill": team_rows,
            "weak_skills": weak,        # best level below intermediate (includes missing)
            "missing_skills": missing,  # nobody has them
        },
        "caveat": "Levels are self-declared. These percentages are a compatibility guide, "
                  "not a prediction of how the team will work.",
    }

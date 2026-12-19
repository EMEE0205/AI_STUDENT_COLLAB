"""My profile: completeness and what is missing. Contact details are never returned."""
from __future__ import annotations

from app.agent import backend as app
from app.agent.models import ToolSpec
from app.agent.tools._common import schema


def get_my_profile(ctx, conn, a):
    card = app.own_profile(conn, ctx.me)
    comp = card["completeness"]
    return {
        "name": card["name"], "college": card["college"], "bio": card.get("bio"),
        "visibility": card["visibility"], "verified": card["verified"],
        "skills": [{"skill": s["skill"], "role": s["role"], "level": s["level"],
                    "has_proof_link": bool(s["proof_link"])} for s in card["skills"]],
        "preferred_roles": [r["name"] for r in card["preferred_roles"]],
        "interests": card["interests"], "availability": card["availability"],
        "projects_count": card["projects_count"], "competitions_count": card["competitions_count"],
        "completeness_percent": comp["percent"], "missing_parts": comp["missing"],
        "_summary": "Your profile (read live from the database)",
    }


SPEC = ToolSpec(
    name="get_my_profile",
    description="The logged-in student's own profile: skills with levels, roles, availability, and what is missing "
                "(completeness). Contact details are not included.",
    parameters=schema({}), handler=get_my_profile, label="Reading your profile")

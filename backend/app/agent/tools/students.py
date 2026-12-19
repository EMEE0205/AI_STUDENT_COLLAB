"""Search and view other students. Same privacy rules as the Browse page; contacts never returned."""
from __future__ import annotations

from app.agent import backend as app
from app.agent.errors import ToolError
from app.agent.models import ToolSpec
from app.agent.tools._common import UUID_ARG, resolve_student, schema


def _card(c: dict) -> dict:
    return {"student_id": str(c["id"]), "name": c["name"], "college": c["college"], "bio": c["bio"],
            "verified": c["verified"], "sample_data_label": c["sample_data_label"],
            "skills": [{"skill": s["skill"], "role": s["role"], "level": s["level"]} for s in c["skills"]],
            "preferred_roles": [r["name"] for r in c["preferred_roles"]], "interests": c["interests"],
            "availability": c["availability"], "projects_count": c["projects_count"],
            "competitions_count": c["competitions_count"]}


def search_students(ctx, conn, a):
    tax = app.load_taxonomy(conn)
    role_id = None
    if a.get("role_name"):
        role_id = next((i for i, n in tax.role_names.items() if n.lower().replace("/", "") == a["role_name"].lower().replace("/", "")
                        or a["role_name"].lower() in n.lower()), None)
        if role_id is None:
            raise ToolError(f"No role is called '{a['role_name']}'. Use get_catalog to see available roles.")

    requested_skills = a.get("skill_names") or ([a["skill_name"]] if a.get("skill_name") else [])
    skill_ids = []
    for name in requested_skills:
        exact = [i for i, n in tax.skill_names.items() if n.lower() == name.lower()]
        matches = exact or [i for i, n in tax.skill_names.items() if name.lower() in n.lower()]
        if len(matches) != 1:
            raise ToolError(f"No unique skill matches '{name}'. Use get_catalog to see available skills.")
        skill_ids.append(matches[0])

    limit = a.get("limit", 10)
    filters = {
        "q": a.get("name"), "role_id": role_id, "interest": a.get("interest"),
        "college": a.get("college"), "weekdays": a.get("weekdays"), "weekends": a.get("weekends"),
        "offset": 0, "me": ctx.me, "conn": conn,
    }
    if skill_ids:
        # Intersect separate indexed skill searches so every requested skill must be present.
        searches = [
            app.students_router.search_students(skill_id=skill_id, limit=50, **filters)["results"]
            for skill_id in skill_ids
        ]
        matching_ids = set(c["id"] for c in searches[0])
        for rows in searches[1:]:
            matching_ids.intersection_update(c["id"] for c in rows)
        raw_cards = [c for c in searches[0] if c["id"] in matching_ids][:limit]
    else:
        raw_cards = app.students_router.search_students(
            skill_id=None, limit=limit, **filters)["results"]

    cards = [_card(c) for c in raw_cards]
    out = {"students": cards, "count": len(cards),
           "filters_used": {k: v for k, v in a.items() if v not in (None, "")},
           "_caveats": ["Only profiles that are set to 'everyone' appear in browse-style search. Hidden, "
                        "event-only and blocked profiles are never listed."],
           "_summary": f"{len(cards)} students matching the filters (read live)"}
    if not cards:
        out["not_found_four_parts"] = {
            "1_what_was_searched": out["filters_used"] or "all visible students",
            "2_why_nothing_matched": ["No visible student matches every filter together."],
            "3_alternatives": ["Remove one filter (for example the college or availability)",
                               "Try find_teammates, which also includes event-only profiles"],
            "4_next_steps": ["Relax a filter and search again", "Invite friends to create profiles"]}
    return out


def get_student(ctx, conn, a):
    row = resolve_student(ctx, conn, a.get("student_id"), a.get("student_name"))
    card = _card(app.public_cards(conn, [row["id"]], viewer=ctx.me["id"])[0])
    card["contact_note"] = None
    return {"student": card, "_summary": f"Public profile of {card['name']}",
            "_caveats": ["Contact details are never shown by the assistant. Open the student's page to see "
                         "them if you are connected."]}


SPECS = [
    ToolSpec("search_students", "Browse visible students with filters (name, role, one or more skills, interest, "
             "college, weekdays, weekends). Every requested skill must match. Use interest for profile interests "
             "(for example, 'interested in AI'); use skill_name/skill_names for listed skills. For ranked event "
             "recommendations use find_teammates instead.",
             schema({"name": {"type": "string", "maxLength": 100}, "role_name": {"type": "string", "maxLength": 30},
                     "skill_name": {"type": "string", "maxLength": 60},
                     "skill_names": {"type": "array", "items": {"type": "string", "maxLength": 60}, "maxItems": 10},
                     "interest": {"type": "string", "maxLength": 50},
                     "college": {"type": "string", "maxLength": 150},
                     "weekdays": {"type": "boolean"}, "weekends": {"type": "boolean"},
                     "limit": {"type": "integer", "minimum": 1, "maximum": 20}}),
             search_students, label="Searching students"),
    ToolSpec("get_student", "Another student's public profile card (skills, roles, availability). No contact details.",
             schema({"student_id": UUID_ARG, "student_name": {"type": "string", "maxLength": 100}}),
             get_student, label="Reading the profile"),
]

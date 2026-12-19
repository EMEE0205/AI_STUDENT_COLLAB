"""Invitations (read) and invitation drafts. Sending happens only through the confirmation card."""
from __future__ import annotations

from app.agent import backend as app
from app.agent.models import ToolSpec
from app.agent.tools._common import UUID_ARG, resolve_event, resolve_student, resolve_team, schema


def list_invitations(ctx, conn, a):
    box = a.get("box", "inbox")
    app.invitations_router.expire_old(conn)
    column = "i.receiver_id" if box == "inbox" else "i.sender_id"
    query = f"""SELECT i.id, i.kind::text AS kind, i.status::text AS status, i.created_at, i.expires_at,
                       t.name AS team_name, e.name AS event_name, r.name AS role,
                       ss.name AS sender_name, rs.name AS receiver_name
                FROM invitations i JOIN teams t ON t.id = i.team_id
                JOIN events e ON e.id = t.event_id
                JOIN students ss ON ss.id = i.sender_id JOIN students rs ON rs.id = i.receiver_id
                LEFT JOIN roles r ON r.id = i.role_id
                WHERE {column} = %s"""
    params = [ctx.me["id"]]
    if a.get("status"):
        query += " AND i.status = %s"
        params.append(a["status"])
    rows = conn.execute(query + " ORDER BY i.created_at DESC", params).fetchall()
    items = [{"invitation_id": str(r["id"]), "kind": r["kind"], "status": r["status"], "team": r["team_name"],
              "event": r["event_name"], "role": r["role"],
              "from": r["sender_name"], "to": r["receiver_name"], "expires_at": r["expires_at"]} for r in rows[:15]]
    return {"box": a.get("box", "inbox"), "invitations": items, "count": len(rows),
            "_summary": f"{len(rows)} invitations in your {a.get('box', 'inbox')} (read live)"}


def draft_invite(ctx, conn, a):
    """A short, factual invitation message built from real data. The student edits it; nothing is sent."""
    team = resolve_team(ctx, conn, a.get("team_id"), a.get("team_name"))
    student = resolve_student(ctx, conn, a.get("student_id"), a.get("student_name"))
    role_name = None
    shared = []
    if a.get("role_id"):
        tax = app.load_taxonomy(conn)
        role_name = tax.role_names.get(a["role_id"])
        req = app.required_skills_by_role(conn, tax, team["event_id"], [a["role_id"]])[a["role_id"]]
        theirs = app.load_candidates(conn, [student["id"]])[str(student["id"])]
        shared = [tax.skill_names[s] for s in req if s in theirs.skills]
    first = student["name"].split()[0]
    parts = [f"Hi {first}, I'm {ctx.me['name'].split()[0]}. We're building a team for {team['event_name']} "
             f"(team: {team['name']})"]
    if role_name:
        parts.append(f"and we'd love to have you as our {role_name}")
    if shared:
        parts.append(f"because you list {', '.join(shared[:3])}")
    text = " ".join(parts).rstrip(".") + ". Would you like to join us? Happy to chat about the plan first."
    return {"draft_message": text, "team": team["name"], "student": student["name"], "role": role_name,
            "skills_mentioned": shared[:3], "length_ok": len(text) <= 500,
            "_caveats": ["This is a draft built from the profile data. Nothing has been sent."],
            "_summary": f"Invitation draft for {student['name']} (nothing sent)"}


SPECS = [
    ToolSpec("list_invitations", "The student's invitations and join requests (inbox = received, sent = sent).",
             schema({"box": {"type": "string", "enum": ["inbox", "sent"]},
                     "status": {"type": "string", "enum": ["pending", "accepted", "declined", "withdrawn", "expired"]}}),
             list_invitations, label="Reading invitations", readonly=False),
    ToolSpec("draft_invite", "Draft a short invitation message for a student to join one of the student's teams. "
             "Only drafts text: it does not send anything.",
             schema({"team_id": UUID_ARG, "team_name": {"type": "string", "maxLength": 80},
                     "student_id": UUID_ARG, "student_name": {"type": "string", "maxLength": 100},
                     "role_id": {"type": "integer", "minimum": 1}}),
             draft_invite, label="Drafting the message"),
]

"""All write actions. Each one has prepare (checks + preview), execute and, where possible, undo.

Execute calls the app's own route functions, so the app's rules are enforced again at confirm time.
"""
from __future__ import annotations

from typing import Optional
from uuid import UUID

from app.agent import backend as app
from app.agent.actions import ActionDef, Prepared, register_action
from app.agent.errors import ToolError
from app.agent.security.sanitize import clean_text
from app.agent.tools._common import (
    UUID_ARG, resolve_event, resolve_roles, resolve_student, resolve_team, schema,
)

TEAM_ARGS = {"team_id": UUID_ARG, "team_name": {"type": "string", "maxLength": 80}}
STUDENT_ARGS = {"student_id": UUID_ARG, "student_name": {"type": "string", "maxLength": 100}}
EVENT_ARGS = {"event_id": {"type": "integer", "minimum": 1}, "event_name": {"type": "string", "maxLength": 100}}


def _quote(text: str) -> str:
    return f"\u201c{text}\u201d"


def _one_role(conn, role_id, role_name) -> tuple[Optional[int], Optional[str]]:
    if not role_id and not role_name:
        return None, None
    ids, tax = resolve_roles(conn, [role_id] if role_id else None, [role_name] if role_name else None)
    return ids[0], tax.role_names[ids[0]]


def _message(raw: str) -> str:
    text = clean_text(raw or "", 500)
    if not text:
        raise ToolError("A short message is required.")
    return text


# ------------------------------------------------------------------ 1. send an invitation
def _inv_prepare(ctx, conn, a) -> Prepared:
    team = resolve_team(ctx, conn, a.get("team_id"), a.get("team_name"))
    app.require_lead(conn, team["id"], ctx.me["id"])
    student = resolve_student(ctx, conn, a.get("student_id"), a.get("student_name"))
    if student["id"] == ctx.me["id"]:
        raise ToolError("You cannot invite yourself.")
    if team["status"] == "closed":
        raise ToolError("This team is closed.")
    if app.member_count(conn, team["id"]) >= team["max_size"]:
        raise ToolError("This team is full. Open another slot first.")
    if app.invitations_router._in_team_for_event(conn, student["id"], team["event_id"]):
        raise ToolError(f"{student['name']} is already in a team for this event.")
    dup = conn.execute("SELECT 1 FROM invitations WHERE team_id = %s AND sender_id = %s AND receiver_id = %s "
                       "AND status = 'pending'", (team["id"], ctx.me["id"], student["id"])).fetchone()
    if dup:
        raise ToolError(f"You already have a pending invitation to {student['name']} for this team.")
    sent = conn.execute("SELECT count(*) AS n FROM invitations WHERE sender_id = %s AND created_at > now() - "
                        "interval '1 day'", (ctx.me["id"],)).fetchone()["n"]
    limit = ctx.settings.max_invites_per_day
    if sent >= limit:
        raise ToolError(f"The daily invitation limit ({limit}) is reached. Try again tomorrow.")
    role_id, role_name = _one_role(conn, a.get("role_id"), a.get("role_name"))
    msg = _message(a.get("message", ""))
    return Prepared(
        args={"team_id": str(team["id"]), "student_id": str(student["id"]), "role_id": role_id, "message": msg,
              "student_name": student["name"], "team_name": team["name"]},
        summary=f"Send an invitation to {student['name']} to join {team['name']}",
        details=[f"To: {student['name']} ({student['college']})", f"Team: {team['name']} ({team['event_name']})",
                 f"Role: {role_name or 'not specified'}", f"Message: {_quote(msg)}",
                 f"Invitations left today after this one: {limit - sent - 1} of {limit}"],
        undoable=True, undo_note="Undo withdraws the invitation. The student may already have been notified.")


def _inv_execute(ctx, conn, a):
    body = app.InvitationCreate(kind="invite", team_id=UUID(a["team_id"]), receiver_id=UUID(a["student_id"]),
                                role_id=a.get("role_id"), message=a["message"])
    inv = app.invitations_router.send(body, ctx.me, conn)
    return {"message": f"Invitation sent to {a['student_name']}.", "invitation_id": str(inv["id"])}, \
           {"invitation_id": str(inv["id"])}


def _withdraw_undo(ctx, conn, p) -> str:
    app.invitations_router.withdraw(UUID(p["invitation_id"]), ctx.me, conn)
    return "Invitation withdrawn."


register_action(ActionDef(
    "send_invitation", "Invite a student to one of the student's teams (the student must be the team lead). "
    "A short message is required.",
    schema({**TEAM_ARGS, **STUDENT_ARGS, "role_id": {"type": "integer", "minimum": 1},
            "role_name": {"type": "string", "maxLength": 30},
            "message": {"type": "string", "minLength": 1, "maxLength": 500}}, ["message"]),
    _inv_prepare, _inv_execute, _withdraw_undo, "Preparing the invitation"))


# ------------------------------------------------------------------ 2. answer / withdraw an invitation
def _my_invitation(conn, ctx, inv_id: str, as_receiver: bool) -> dict:
    col = "receiver_id" if as_receiver else "sender_id"
    row = conn.execute(
        f"""SELECT i.id, i.kind, i.status, i.expires_at, i.team_id, i.sender_id, i.receiver_id,
                   t.name AS team_name, e.name AS event_name, ss.name AS sender_name, rs.name AS receiver_name
            FROM invitations i JOIN teams t ON t.id = i.team_id JOIN events e ON e.id = t.event_id
            JOIN students ss ON ss.id = i.sender_id JOIN students rs ON rs.id = i.receiver_id
            WHERE i.id = %s AND i.{col} = %s""", (inv_id, ctx.me["id"])).fetchone()
    if not row:
        raise ToolError("Invitation not found.")
    if row["status"] != "pending" or row["expires_at"] < conn.execute("SELECT now() AS n").fetchone()["n"]:
        raise ToolError("This request is no longer pending.")
    return row


def _respond_prepare(ctx, conn, a) -> Prepared:
    inv = _my_invitation(conn, ctx, a["invitation_id"], True)
    accept = a["accept"]
    who = inv["sender_name"]
    kind = "invitation" if inv["kind"] == "invite" else "join request"
    joiner = "You" if inv["kind"] == "invite" else who
    return Prepared(
        args={"invitation_id": a["invitation_id"], "accept": accept, "team_name": inv["team_name"]},
        summary=f"{'Accept' if accept else 'Decline'} the {kind} from {who} for {inv['team_name']}",
        details=[f"From: {who}", f"Team: {inv['team_name']} ({inv['event_name']})",
                 (f"{joiner} will join {inv['team_name']}." if accept else f"{who} will be told it was declined."),
                 "The assistant cannot undo this."], undoable=False)


def _respond_execute(ctx, conn, a):
    res = app.invitations_router.respond(UUID(a["invitation_id"]), app.InvitationRespond(accept=a["accept"]),
                                         ctx.me, conn)
    return {"message": "Accepted." if a["accept"] else "Declined.", "status": res["status"]}, None


register_action(ActionDef(
    "respond_to_invitation", "Accept or decline an invitation or join request the student received.",
    schema({"invitation_id": UUID_ARG, "accept": {"type": "boolean"}}, ["invitation_id", "accept"]),
    _respond_prepare, _respond_execute, None, "Preparing the answer"))


def _withdraw_prepare(ctx, conn, a) -> Prepared:
    inv = _my_invitation(conn, ctx, a["invitation_id"], False)
    return Prepared(args={"invitation_id": a["invitation_id"]},
                    summary=f"Withdraw your request to {inv['receiver_name']} for {inv['team_name']}",
                    details=[f"To: {inv['receiver_name']}", f"Team: {inv['team_name']}", "The assistant cannot undo this."])


def _withdraw_execute(ctx, conn, a):
    app.invitations_router.withdraw(UUID(a["invitation_id"]), ctx.me, conn)
    return {"message": "Request withdrawn."}, None


register_action(ActionDef(
    "withdraw_invitation", "Withdraw an invitation or request the student sent that is still pending.",
    schema({"invitation_id": UUID_ARG}, ["invitation_id"]), _withdraw_prepare, _withdraw_execute, None,
    "Preparing the withdrawal"))


# ------------------------------------------------------------------ 3. create a team
def _team_prepare(ctx, conn, a) -> Prepared:
    event = resolve_event(ctx, conn, a.get("event_id"), a.get("event_name"))
    if conn.execute("SELECT 1 FROM team_members WHERE student_id = %s AND event_id = %s",
                    (ctx.me["id"], event["id"])).fetchone():
        raise ToolError("You are already in a team for this event.")
    name = clean_text(a["name"], 80)
    if not name:
        raise ToolError("The team needs a name.")
    roles, tax = ([], None)
    if a.get("role_ids") or a.get("role_names"):
        roles, tax = resolve_roles(conn, a.get("role_ids"), a.get("role_names"))
    else:
        tax = app.load_taxonomy(conn)
    my_role, my_role_name = _one_role(conn, None, a.get("my_role_name"))
    size = a.get("max_size", 4)
    goal = clean_text(a.get("goal", ""), 300) or None
    return Prepared(
        args={"event_id": event["id"], "name": name, "goal": goal, "max_size": size,
              "needed_role_ids": roles, "my_role_id": my_role},
        summary=f"Create the team {name} for {event['name']}",
        details=[f"Event: {event['name']}", f"Team name: {name}", f"Goal: {goal or 'none'}", f"Team size: up to {size}",
                 f"Roles needed: {', '.join(tax.role_names[r] for r in roles) or 'none yet'}",
                 f"Your role: {my_role_name or 'your first preferred role'}", "You become the team lead."],
        undoable=True, undo_note="Undo removes the team, as long as nobody else has joined it.")


def _team_execute(ctx, conn, a):
    d = app.teams_router.create_team(app.TeamCreate(**a), ctx.me, conn)
    tid = str(d["team"]["id"])
    return {"message": f"Team {a['name']} created.", "team_id": tid}, {"team_id": tid}


def _team_undo(ctx, conn, p) -> str:
    if app.member_count(conn, UUID(p["team_id"])) != 1:
        raise ToolError("Somebody has joined the team, so it cannot be removed by undo.")
    app.teams_router.leave_team(UUID(p["team_id"]), ctx.me, conn)
    return "Team removed."


register_action(ActionDef(
    "create_team", "Create a team for an event. The student becomes the team lead.",
    schema({**EVENT_ARGS, "name": {"type": "string", "minLength": 1, "maxLength": 80},
            "goal": {"type": "string", "maxLength": 300}, "max_size": {"type": "integer", "minimum": 2, "maximum": 10},
            "role_ids": {"type": "array", "items": {"type": "integer"}, "maxItems": 6},
            "role_names": {"type": "array", "items": {"type": "string", "maxLength": 30}, "maxItems": 6},
            "my_role_name": {"type": "string", "maxLength": 30}}, ["name"]),
    _team_prepare, _team_execute, _team_undo, "Preparing the team"))


# ------------------------------------------------------------------ 4. workspace tasks and links
def _member_id(conn, team_id, name: Optional[str]):
    if not name:
        return None, None
    rows = conn.execute("SELECT s.id, s.name FROM team_members tm JOIN students s ON s.id = tm.student_id "
                        "WHERE tm.team_id = %s AND s.name ILIKE %s", (team_id, f"%{name}%")).fetchall()
    if len(rows) != 1:
        raise ToolError(f"'{name}' is not (clearly) a member of this team.")
    return rows[0]["id"], rows[0]["name"]


def _task_prepare(ctx, conn, a) -> Prepared:
    team = resolve_team(ctx, conn, a.get("team_id"), a.get("team_name"))
    title = clean_text(a["title"], 200)
    owner_id, owner_name = _member_id(conn, team["id"], a.get("owner_name"))
    return Prepared(args={"team_id": str(team["id"]), "title": title, "owner_id": str(owner_id) if owner_id else None},
                    summary=f"Add the task {_quote(title)} to {team['name']}",
                    details=[f"Team: {team['name']}", f"Task: {title}", f"Owner: {owner_name or 'nobody yet'}"],
                    undoable=True, undo_note="Undo deletes the task.")


def _task_execute(ctx, conn, a):
    row = app.teams_router.add_task(UUID(a["team_id"]), app.TaskCreate(
        title=a["title"], owner_id=UUID(a["owner_id"]) if a["owner_id"] else None), ctx.me, conn)
    return {"message": "Task added."}, {"team_id": a["team_id"], "task_id": str(row["id"])}


def _task_undo(ctx, conn, p) -> str:
    app.teams_router.delete_task(UUID(p["team_id"]), UUID(p["task_id"]), ctx.me, conn)
    return "Task deleted."


register_action(ActionDef(
    "add_task", "Add a task to a team's workspace (optionally with an owner who is a team member).",
    schema({**TEAM_ARGS, "title": {"type": "string", "minLength": 1, "maxLength": 200},
            "owner_name": {"type": "string", "maxLength": 100}}, ["title"]),
    _task_prepare, _task_execute, _task_undo, "Preparing the task"))


def _status_prepare(ctx, conn, a) -> Prepared:
    team = resolve_team(ctx, conn, a.get("team_id"), a.get("team_name"))
    rows = conn.execute("SELECT id, title, status::text AS status FROM team_tasks WHERE team_id = %s", (team["id"],)).fetchall()
    if a.get("task_id"):
        rows = [r for r in rows if str(r["id"]) == a["task_id"]]
    elif a.get("task_title"):
        rows = [r for r in rows if a["task_title"].lower() in r["title"].lower()]
    if len(rows) != 1:
        raise ToolError("I could not tell which task you mean. Use get_workspace and pick one." if rows
                        else "I could not find that task.")
    t = rows[0]
    if t["status"] == a["status"]:
        raise ToolError(f"The task is already {a['status']}.")
    return Prepared(args={"team_id": str(team["id"]), "task_id": str(t["id"]), "status": a["status"],
                          "previous": t["status"]},
                    summary=f"Move the task {_quote(t['title'])} to {a['status']}",
                    details=[f"Team: {team['name']}", f"Task: {t['title']}", f"Status: {t['status']} \u2192 {a['status']}"],
                    undoable=True, undo_note="Undo puts the task back to its old status.")


def _status_execute(ctx, conn, a):
    app.teams_router.update_task(UUID(a["team_id"]), UUID(a["task_id"]), app.TaskUpdate(status=a["status"]), ctx.me, conn)
    return {"message": "Task updated."}, {"team_id": a["team_id"], "task_id": a["task_id"], "status": a["previous"]}


def _status_undo(ctx, conn, p) -> str:
    app.teams_router.update_task(UUID(p["team_id"]), UUID(p["task_id"]), app.TaskUpdate(status=p["status"]), ctx.me, conn)
    return "Task status restored."


register_action(ActionDef(
    "update_task_status", "Change a task's status (todo, in_progress, done) in a team's workspace.",
    schema({**TEAM_ARGS, "task_id": UUID_ARG, "task_title": {"type": "string", "maxLength": 200},
            "status": {"type": "string", "enum": ["todo", "in_progress", "done"]}}, ["status"]),
    _status_prepare, _status_execute, _status_undo, "Preparing the task update"))


def _link_prepare(ctx, conn, a) -> Prepared:
    team = resolve_team(ctx, conn, a.get("team_id"), a.get("team_name"))
    label, url = clean_text(a["label"], 60), a["url"].strip()
    if not url.lower().startswith(("http://", "https://")):
        raise ToolError("Links must start with http:// or https://")
    return Prepared(args={"team_id": str(team["id"]), "label": label, "url": url},
                    summary=f"Add the link {_quote(label)} to {team['name']}",
                    details=[f"Team: {team['name']}", f"Label: {label}", f"URL: {url}"],
                    undoable=True, undo_note="Undo removes the link.")


def _link_execute(ctx, conn, a):
    row = app.teams_router.add_link(UUID(a["team_id"]), app.LinkCreate(label=a["label"], url=a["url"]), ctx.me, conn)
    return {"message": "Link added."}, {"team_id": a["team_id"], "link_id": str(row["id"])}


def _link_undo(ctx, conn, p) -> str:
    app.teams_router.delete_link(UUID(p["team_id"]), UUID(p["link_id"]), ctx.me, conn)
    return "Link removed."


register_action(ActionDef(
    "add_team_link", "Add a link (Drive, GitHub, WhatsApp...) to a team's workspace.",
    schema({**TEAM_ARGS, "label": {"type": "string", "minLength": 1, "maxLength": 60},
            "url": {"type": "string", "minLength": 8, "maxLength": 500}}, ["label", "url"]),
    _link_prepare, _link_execute, _link_undo, "Preparing the link"))


def _roles_prepare(ctx, conn, a) -> Prepared:
    team = resolve_team(ctx, conn, a.get("team_id"), a.get("team_name"))
    app.require_lead(conn, team["id"], ctx.me["id"])
    ids, tax = resolve_roles(conn, a.get("role_ids"), a.get("role_names"))
    old = [r["role_id"] for r in conn.execute("SELECT role_id FROM team_needed_roles WHERE team_id = %s ORDER BY role_id", (team["id"],))]
    return Prepared(args={"team_id": str(team["id"]), "role_ids": ids, "previous": old},
                    summary=f"Set the roles {team['name']} needs to {', '.join(tax.role_names[i] for i in ids)}",
                    details=[f"Team: {team['name']}", f"Needed roles now: {', '.join(tax.role_names[i] for i in old) or 'none'}",
                             f"Needed roles after: {', '.join(tax.role_names[i] for i in ids)}"],
                    undoable=True, undo_note="Undo restores the old list of needed roles.")


def _roles_execute(ctx, conn, a):
    app.teams_router.set_needed_roles(UUID(a["team_id"]), app.NeededRolesUpdate(role_ids=a["role_ids"]), ctx.me, conn)
    return {"message": "Needed roles updated."}, {"team_id": a["team_id"], "role_ids": a["previous"]}


def _roles_undo(ctx, conn, p) -> str:
    app.teams_router.set_needed_roles(UUID(p["team_id"]), app.NeededRolesUpdate(role_ids=p["role_ids"]), ctx.me, conn)
    return "Needed roles restored."


register_action(ActionDef(
    "set_needed_roles", "Set which roles a team still needs (team lead only).",
    schema({**TEAM_ARGS, "role_ids": {"type": "array", "items": {"type": "integer"}, "maxItems": 6},
            "role_names": {"type": "array", "items": {"type": "string", "maxLength": 30}, "maxItems": 6}}),
    _roles_prepare, _roles_execute, _roles_undo, "Preparing the roles"))


# ------------------------------------------------------------------ 5. my profile
def _profile_in(card: dict) -> dict:
    return {"name": card["name"], "college": card["college"], "phone": card.get("phone"), "bio": card.get("bio"),
            "visibility": card["visibility"], "projects_count": card["projects_count"],
            "competitions_count": card["competitions_count"],
            "skills": [{"skill_id": s["skill_id"], "level": s["level"], "proof_link": s["proof_link"]} for s in card["skills"]],
            "preferred_role_ids": [r["id"] for r in card["preferred_roles"]], "interests": card["interests"],
            "weekdays": card["availability"]["weekdays"], "weekends": card["availability"]["weekends"],
            "hours_per_week": card["availability"]["hours_per_week"]}


def _profile_update(ctx, conn, data: dict) -> None:
    app.students_router.update_my_profile(app.ProfileIn(**data), ctx.me, conn)


def _skill_prepare(ctx, conn, a) -> Prepared:
    tax = app.load_taxonomy(conn)
    sid = a.get("skill_id") or next((i for i, n in tax.skill_names.items() if n.lower() == a.get("skill_name", "").lower()), None)
    if sid is None and a.get("skill_name"):
        sid = next((i for i, n in tax.skill_names.items() if a["skill_name"].lower() in n.lower()), None)
    if sid not in tax.skill_names:
        raise ToolError("Unknown skill. Use get_catalog to see the skills.")
    card = app.own_profile(conn, ctx.me)
    old = _profile_in(card)
    new = dict(old, skills=[s for s in old["skills"] if s["skill_id"] != sid] + [
        {"skill_id": sid, "level": a["level"], "proof_link": a.get("proof_link")}])
    app.ProfileIn(**new)                                     # validate now (also checks the link format)
    was = next((s["level"] for s in old["skills"] if s["skill_id"] == sid), None)
    return Prepared(args={"new": new, "old": old},
                    summary=f"Set {tax.skill_names[sid]} to {a['level']} on your profile",
                    details=[f"Skill: {tax.skill_names[sid]}", f"Level: {was or 'not listed'} \u2192 {a['level']}",
                             f"Proof link: {a.get('proof_link') or 'none'}",
                             "Levels are self-declared: choose the level that matches what you have done."],
                    undoable=True, undo_note="Undo restores your profile as it was.")


def _profile_execute(ctx, conn, a):
    _profile_update(ctx, conn, a["new"])
    return {"message": "Profile updated."}, {"old": a["old"]}


def _profile_undo(ctx, conn, p) -> str:
    _profile_update(ctx, conn, p["old"])
    return "Profile restored."


register_action(ActionDef(
    "add_skill_to_profile", "Add a skill to the student's own profile, or change its level.",
    schema({"skill_id": {"type": "integer", "minimum": 1}, "skill_name": {"type": "string", "maxLength": 60},
            "level": {"type": "string", "enum": ["beginner", "intermediate", "advanced"]},
            "proof_link": {"type": "string", "maxLength": 500}}, ["level"]),
    _skill_prepare, _profile_execute, _profile_undo, "Preparing the profile change"))


def _avail_prepare(ctx, conn, a) -> Prepared:
    if not any(k in a for k in ("weekdays", "weekends", "hours_per_week")):
        raise ToolError("Say what to change: weekdays, weekends or hours_per_week.")
    card = app.own_profile(conn, ctx.me)
    old = _profile_in(card)
    new = dict(old, **{k: a[k] for k in ("weekdays", "weekends", "hours_per_week") if k in a})
    app.ProfileIn(**new)
    lines = [f"{k.replace('_', ' ').title()}: {old[k]} \u2192 {new[k]}" for k in ("weekdays", "weekends", "hours_per_week") if old[k] != new[k]]
    if not lines:
        raise ToolError("Your availability is already set like that.")
    return Prepared(args={"new": new, "old": old}, summary="Change your availability", details=lines,
                    undoable=True, undo_note="Undo restores your profile as it was.")


register_action(ActionDef(
    "set_availability", "Change the student's own availability (weekdays, weekends, hours per week).",
    schema({"weekdays": {"type": "boolean"}, "weekends": {"type": "boolean"},
            "hours_per_week": {"type": "integer", "minimum": 0, "maximum": 80}}),
    _avail_prepare, _profile_execute, _profile_undo, "Preparing the profile change"))


# ------------------------------------------------------------------ 6. safety and settings
def _block_prepare(ctx, conn, a) -> Prepared:
    s = resolve_student(ctx, conn, a.get("student_id"), a.get("student_name"))
    if s["id"] == ctx.me["id"]:
        raise ToolError("You cannot block yourself.")
    return Prepared(args={"student_id": str(s["id"]), "name": s["name"]}, summary=f"Block {s['name']}",
                    details=[f"Student: {s['name']} ({s['college']})",
                             "You will disappear from each other's results and cannot invite each other.",
                             "Pending requests between you are withdrawn."],
                    undoable=True, undo_note="Undo unblocks them. Requests that were withdrawn are not restored.")


def _block_execute(ctx, conn, a):
    app.safety_router.block(app.BlockIn(student_id=UUID(a["student_id"])), ctx.me, conn)
    return {"message": f"{a['name']} is blocked."}, {"student_id": a["student_id"]}


def _block_undo(ctx, conn, p) -> str:
    app.safety_router.unblock(UUID(p["student_id"]), ctx.me, conn)
    return "Unblocked."


register_action(ActionDef(
    "block_student", "Block a student.", schema({**STUDENT_ARGS}), _block_prepare, _block_execute, _block_undo,
    "Preparing the block"))


def _report_prepare(ctx, conn, a) -> Prepared:
    s = resolve_student(ctx, conn, a.get("student_id"), a.get("student_name"))
    if s["id"] == ctx.me["id"]:
        raise ToolError("You cannot report yourself.")
    details = clean_text(a.get("details", ""), 500) or None
    return Prepared(args={"student_id": str(s["id"]), "reason": a["reason"], "details": details, "name": s["name"]},
                    summary=f"Report {s['name']} ({a['reason'].replace('_', ' ')})",
                    details=[f"Student: {s['name']}", f"Reason: {a['reason'].replace('_', ' ')}",
                             f"Details: {details or 'none'}", "The assistant cannot undo a report."])


def _report_execute(ctx, conn, a):
    app.safety_router.report(app.ReportIn(student_id=UUID(a["student_id"]), reason=a["reason"], details=a["details"]),
                             ctx.me, conn)
    return {"message": "Report sent."}, None


register_action(ActionDef(
    "report_student", "Report a student (spam, fake_profile, harassment, inappropriate, other).",
    schema({**STUDENT_ARGS, "reason": {"type": "string", "enum": ["spam", "fake_profile", "harassment", "inappropriate", "other"]},
            "details": {"type": "string", "maxLength": 500}}, ["reason"]),
    _report_prepare, _report_execute, None, "Preparing the report"))


def _notif_prepare(ctx, conn, a) -> Prepared:
    keys = [k for k in ("invites", "team_updates", "deadlines") if k in a]
    if not keys:
        raise ToolError("Say which setting to change: invites, team_updates or deadlines.")
    row = conn.execute("SELECT invites, team_updates, deadlines FROM notification_settings WHERE student_id = %s",
                       (ctx.me["id"],)).fetchone() or {"invites": True, "team_updates": True, "deadlines": True}
    new = dict(row, **{k: a[k] for k in keys})
    return Prepared(args={"new": new, "old": dict(row)}, summary="Change your notification settings",
                    details=[f"{k.replace('_', ' ').title()}: {'on' if row[k] else 'off'} \u2192 {'on' if new[k] else 'off'}"
                             for k in keys if row[k] != new[k]] or ["No change: already set like that."],
                    undoable=True, undo_note="Undo restores the old settings.")


def _notif_execute(ctx, conn, a):
    app.notifications_router.update_settings(app.NotificationSettingsIn(**a["new"]), ctx.me, conn)
    return {"message": "Notification settings updated."}, {"old": a["old"]}


def _notif_undo(ctx, conn, p) -> str:
    app.notifications_router.update_settings(app.NotificationSettingsIn(**p["old"]), ctx.me, conn)
    return "Notification settings restored."


register_action(ActionDef(
    "update_notification_settings", "Switch notification kinds on or off (invites, team_updates, deadlines).",
    schema({"invites": {"type": "boolean"}, "team_updates": {"type": "boolean"}, "deadlines": {"type": "boolean"}}),
    _notif_prepare, _notif_execute, _notif_undo, "Preparing the settings change"))


# ------------------------------------------------------------------ 7. student connections
def _connection_prepare(ctx, conn, a) -> Prepared:
    student = resolve_student(ctx, conn, a.get("student_id"), a.get("student_name"))
    if student["id"] == ctx.me["id"]:
        raise ToolError("You cannot connect with yourself.")
    if student["visibility"] == "hidden" or app.is_blocked(conn, ctx.me["id"], student["id"]):
        raise ToolError("That student is not available for a connection request.")
    existing = conn.execute(
        """SELECT id, status::text AS status, created_at, responded_at FROM connections
           WHERE LEAST(requester_id, addressee_id) = LEAST(%s::uuid, %s::uuid)
             AND GREATEST(requester_id, addressee_id) = GREATEST(%s::uuid, %s::uuid)""",
        (ctx.me["id"], student["id"], ctx.me["id"], student["id"]),
    ).fetchone()
    if existing and existing["status"] in ("pending", "accepted"):
        raise ToolError("A request is already pending or you are already connected.")
    if existing and existing["status"] == "declined":
        declined_at = existing["responded_at"] or existing["created_at"]
        active = conn.execute(
            "SELECT %s::timestamptz > now() - interval '7 days' AS active", (declined_at,)
        ).fetchone()["active"]
        if active:
            raise ToolError("You can resend the request 7 days after it was declined.")
    sent = app.outbound_requests_today(conn, ctx.me["id"])
    limit = ctx.settings.max_invites_per_day
    if sent >= limit:
        raise ToolError(f"The daily invitation and connection-request limit ({limit}) is reached.")
    note = clean_text(a.get("message", ""), 300) or None
    return Prepared(
        args={"student_id": str(student["id"]), "student_name": student["name"], "message": note},
        summary=f"Send a connection request to {student['name']}",
        details=[f"To: {student['name']} ({student['college']})",
                 f"Note: {_quote(note) if note else 'none'}",
                 f"Requests left today after this one: {limit - sent - 1} of {limit}"],
        undoable=True, undo_note="Undo withdraws the pending request. The student may already have been notified.",
    )


def _connection_execute(ctx, conn, a):
    row = app.connections_router.send(
        app.ConnectionCreate(addressee_id=UUID(a["student_id"]), message=a.get("message")), ctx.me, conn
    )
    return {"message": f"Connection request sent to {a['student_name']}.",
            "connection_id": str(row["id"])}, {"connection_id": str(row["id"])}


def _connection_undo(ctx, conn, payload) -> str:
    app.connections_router.withdraw(UUID(payload["connection_id"]), ctx.me, conn)
    return "Connection request withdrawn."


register_action(ActionDef(
    "send_connection_request", "Prepare a connection request to a visible student. The optional note is drafted for review.",
    schema({**STUDENT_ARGS, "message": {"type": "string", "maxLength": 300}}),
    _connection_prepare, _connection_execute, _connection_undo, "Preparing the connection request"))


def _respond_connection_prepare(ctx, conn, a) -> Prepared:
    row = conn.execute(
        """SELECT c.id, c.requester_id, c.status::text AS status, s.name AS student_name, s.college
           FROM connections c JOIN students s ON s.id = c.requester_id
           WHERE c.id = %s AND c.addressee_id = %s""",
        (a["connection_id"], ctx.me["id"]),
    ).fetchone()
    if not row or row["status"] != "pending" or app.is_blocked(conn, row["requester_id"], ctx.me["id"]):
        raise ToolError("That connection request is not available.")
    accept = a["accept"]
    return Prepared(
        args={"connection_id": str(row["id"]), "accept": accept, "student_name": row["student_name"]},
        summary=f"{'Accept' if accept else 'Decline'} the connection request from {row['student_name']}",
        details=[f"From: {row['student_name']} ({row['college']})",
                 "Accepting opens a private direct chat." if accept else "The request will be declined.",
                 "Accept can be undone by disconnecting. A decline cannot be undone."],
        undoable=accept, undo_note="Undo disconnects this connection; the chat becomes read-only.",
    )


def _respond_connection_execute(ctx, conn, a):
    result = app.connections_router.respond(
        UUID(a["connection_id"]), app.ConnectionRespond(accept=a["accept"]), ctx.me, conn
    )
    return {"message": f"Connection request {'accepted' if a['accept'] else 'declined'}.",
            "status": result["status"]}, ({"connection_id": a["connection_id"]} if a["accept"] else None)


def _respond_connection_undo(ctx, conn, payload) -> str:
    app.connections_router.disconnect(UUID(payload["connection_id"]), ctx.me, conn)
    return "Connection disconnected."


register_action(ActionDef(
    "respond_to_connection", "Prepare to accept or decline a pending connection request received by the student.",
    schema({"connection_id": UUID_ARG, "accept": {"type": "boolean"}}, ["connection_id", "accept"]),
    _respond_connection_prepare, _respond_connection_execute, _respond_connection_undo,
    "Preparing the connection response"))


# ------------------------------------------------------------------ 8. shared checklists
def _checklist_item_prepare(ctx, conn, a) -> Prepared:
    team = resolve_team(ctx, conn, a.get("team_id"), a.get("team_name"))
    checklist = conn.execute(
        "SELECT id, title FROM checklists WHERE id = %s AND team_id = %s",
        (a["checklist_id"], team["id"]),
    ).fetchone()
    if not checklist:
        raise ToolError("Checklist not found in that team.")
    text = clean_text(a["text"], 300)
    if not text:
        raise ToolError("Checklist item text must not be empty.")
    assignee_id, assignee_name = _member_id(conn, team["id"], a.get("assignee_name"))
    return Prepared(
        args={"team_id": str(team["id"]), "checklist_id": str(checklist["id"]), "text": text,
              "assignee_id": str(assignee_id) if assignee_id else None,
              "due_date": a.get("due_date"), "checklist_title": checklist["title"],
              "team_name": team["name"], "assignee_name": assignee_name},
        summary=f"Add a checklist item to {team['name']}",
        details=[f"Checklist: {checklist['title']}", f"Item: {text}",
                 f"Assigned to: {assignee_name or 'nobody yet'}", f"Due date: {a.get('due_date') or 'not set'}"],
        undoable=True, undo_note="Undo removes the checklist item.",
    )


def _checklist_item_execute(ctx, conn, a):
    row = app.workspace_router.add_checklist_item(
        UUID(a["team_id"]), UUID(a["checklist_id"]),
        app.ChecklistItemCreate(text=a["text"],
                                assignee_id=UUID(a["assignee_id"]) if a["assignee_id"] else None,
                                due_date=a["due_date"]),
        ctx.me, conn,
    )
    return {"message": "Checklist item added.", "item_id": str(row["id"])}, {
        "team_id": a["team_id"], "checklist_id": a["checklist_id"], "item_id": str(row["id"]),
    }


def _checklist_item_undo(ctx, conn, payload) -> str:
    app.workspace_router.delete_checklist_item(
        UUID(payload["team_id"]), UUID(payload["checklist_id"]), UUID(payload["item_id"]), ctx.me, conn
    )
    return "Checklist item deleted."


register_action(ActionDef(
    "add_checklist_item", "Prepare an item for one of the logged-in student's shared team checklists.",
    schema({**TEAM_ARGS, "checklist_id": UUID_ARG, "text": {"type": "string", "minLength": 1, "maxLength": 300},
            "assignee_name": {"type": "string", "maxLength": 100}, "due_date": {"type": "string", "format": "date"}},
           ["checklist_id", "text"]),
    _checklist_item_prepare, _checklist_item_execute, _checklist_item_undo,
    "Preparing the checklist item"))

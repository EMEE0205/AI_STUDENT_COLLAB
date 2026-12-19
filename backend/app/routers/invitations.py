"""Invitations (team -> student) and join requests (student -> team lead).

Spam control: a daily limit per sender, a required short message, and pending requests that expire.
"""
from typing import Literal, Optional
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg import Connection

from app.auth import current_student
from app.config import get_settings
from app.db import get_conn
from app.schemas import InvitationCreate, InvitationRespond
from app.services.audit import audit
from app.services.data import load_taxonomy
from app.services.notify import notify
from app.services.profiles import is_blocked
from app.services.rate_limits import outbound_requests_today
from app.services.teams import get_team, member_count, record_activity, refresh_status, require_lead

router = APIRouter(prefix="/api/invitations", tags=["invitations"])


def expire_old(conn: Connection) -> None:
    conn.execute("UPDATE invitations SET status = 'expired' WHERE status = 'pending' AND expires_at < now()")


def _in_team_for_event(conn: Connection, student_id: UUID, event_id: int) -> bool:
    return conn.execute("SELECT 1 FROM team_members WHERE student_id = %s AND event_id = %s",
                        (student_id, event_id)).fetchone() is not None


@router.post("", status_code=201)
def send(body: InvitationCreate, me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    settings = get_settings()
    expire_old(conn)

    sent_today = outbound_requests_today(conn, me["id"])
    if sent_today >= settings.max_invites_per_day:
        raise HTTPException(
            429,
            f"Daily limit reached ({settings.max_invites_per_day} invitations or connection requests per day). Try again tomorrow.",
        )

    team = get_team(conn, body.team_id)
    if team["status"] == "closed":
        raise HTTPException(409, "This team is closed")
    if member_count(conn, body.team_id) >= team["max_size"]:
        raise HTTPException(409, "This team is full")
    if body.role_id is not None and body.role_id not in load_taxonomy(conn).role_names:
        raise HTTPException(422, f"Unknown role id {body.role_id}")

    if body.kind == "invite":
        require_lead(conn, body.team_id, me["id"])
        if body.receiver_id is None:
            raise HTTPException(422, "receiver_id is required for an invitation")
        receiver = conn.execute("SELECT * FROM students WHERE id = %s", (body.receiver_id,)).fetchone()
        if (not receiver or receiver["id"] == me["id"] or receiver["visibility"] == "hidden"
                or is_blocked(conn, me["id"], receiver["id"])):
            raise HTTPException(404, "Student not found")
        if _in_team_for_event(conn, receiver["id"], team["event_id"]):
            raise HTTPException(409, "That student is already in a team for this event")
        receiver_id = receiver["id"]
    else:  # join_request
        if _in_team_for_event(conn, me["id"], team["event_id"]):
            raise HTTPException(409, "You are already in a team for this event")
        lead = conn.execute("SELECT student_id FROM team_members WHERE team_id = %s AND is_lead",
                            (body.team_id,)).fetchone()
        if not lead or is_blocked(conn, me["id"], lead["student_id"]):
            raise HTTPException(404, "Team not found")
        receiver_id = lead["student_id"]

    try:
        inv = conn.execute(
            """INSERT INTO invitations (kind, team_id, sender_id, receiver_id, role_id, message, expires_at)
               VALUES (%s, %s, %s, %s, %s, %s, now() + make_interval(days => %s))
               RETURNING id, kind::text AS kind, team_id, sender_id, receiver_id, role_id, message,
                         status::text AS status, created_at, expires_at""",
            (body.kind, body.team_id, me["id"], receiver_id, body.role_id, body.message,
             settings.invite_expiry_days)).fetchone()
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "You already have a pending request for this student and team")

    if body.kind == "invite":
        notify(conn, receiver_id, "invitation_received",
               f"{me['name']} invited you to join {team['name']} ({team['event_name']}).",
               {"invitation_id": str(inv["id"]), "team_id": str(team["id"])})
    else:
        notify(conn, receiver_id, "join_request_received",
               f"{me['name']} asked to join {team['name']}.",
               {"invitation_id": str(inv["id"]), "team_id": str(team["id"])})
    audit(conn, me["id"], "invitation_sent", {"invitation_id": str(inv["id"]), "kind": body.kind})
    return inv


@router.get("")
def list_invitations(
    box: Literal["inbox", "sent"] = "inbox",
    status: Optional[Literal["pending", "accepted", "declined", "withdrawn", "expired"]] = None,
    me: dict = Depends(current_student),
    conn: Connection = Depends(get_conn),
):
    expire_old(conn)
    column = "i.receiver_id" if box == "inbox" else "i.sender_id"
    sql = f"""SELECT i.id, i.kind::text AS kind, i.status::text AS status, i.message, i.created_at, i.expires_at,
                     i.team_id, t.name AS team_name, e.name AS event_name, r.name AS role,
                     i.sender_id, ss.name AS sender_name, i.receiver_id, rs.name AS receiver_name
              FROM invitations i
              JOIN teams t ON t.id = i.team_id JOIN events e ON e.id = t.event_id
              JOIN students ss ON ss.id = i.sender_id JOIN students rs ON rs.id = i.receiver_id
              LEFT JOIN roles r ON r.id = i.role_id
              WHERE {column} = %s"""
    params: list = [me["id"]]
    if status:
        sql += " AND i.status = %s"
        params.append(status)
    return conn.execute(sql + " ORDER BY i.created_at DESC", params).fetchall()


@router.post("/{invitation_id}/respond")
def respond(invitation_id: UUID, body: InvitationRespond, me: dict = Depends(current_student),
            conn: Connection = Depends(get_conn)):
    expire_old(conn)
    inv = conn.execute("SELECT * FROM invitations WHERE id = %s FOR UPDATE", (invitation_id,)).fetchone()
    if not inv or inv["receiver_id"] != me["id"]:
        raise HTTPException(404, "Invitation not found")
    if inv["status"] != "pending":
        raise HTTPException(409, f"This request is already {inv['status']}")

    team = get_team(conn, inv["team_id"], lock=True)

    if not body.accept:
        conn.execute("UPDATE invitations SET status = 'declined', responded_at = now() WHERE id = %s", (inv["id"],))
        notify(conn, inv["sender_id"], "invitation_declined",
               f"{me['name']} declined your request for {team['name']}.", {"team_id": str(team["id"])})
        audit(conn, me["id"], "invitation_declined", {"invitation_id": str(inv["id"])})
        return {"status": "declined"}

    joiner_id = inv["receiver_id"] if inv["kind"] == "invite" else inv["sender_id"]
    if team["status"] == "closed":
        raise HTTPException(409, "This team is closed")
    if member_count(conn, team["id"]) >= team["max_size"]:
        raise HTTPException(409, "This team is full")
    if _in_team_for_event(conn, joiner_id, team["event_id"]):
        raise HTTPException(409, "That student is already in a team for this event")

    role_id = inv["role_id"]
    if role_id is None:
        pref = conn.execute(
            "SELECT role_id FROM student_preferred_roles WHERE student_id = %s ORDER BY role_id LIMIT 1",
            (joiner_id,)).fetchone()
        role_id = pref["role_id"] if pref else None

    conn.execute(
        "INSERT INTO team_members (team_id, event_id, student_id, role_id) VALUES (%s, %s, %s, %s)",
        (team["id"], team["event_id"], joiner_id, role_id))
    joiner = conn.execute("SELECT name FROM students WHERE id = %s", (joiner_id,)).fetchone()
    record_activity(conn, team["id"], me["id"], "member_joined",
                    f"{joiner['name']} joined “{team['name']}”.", "team", team["id"])
    if role_id is not None:                     # that role is no longer needed
        conn.execute("DELETE FROM team_needed_roles WHERE team_id = %s AND role_id = %s", (team["id"], role_id))
    conn.execute("UPDATE invitations SET status = 'accepted', responded_at = now() WHERE id = %s", (inv["id"],))
    # the joiner is now busy for this event: close their other pending requests for it
    conn.execute(
        """UPDATE invitations i SET status = 'expired'
           FROM teams t WHERE t.id = i.team_id AND t.event_id = %s AND i.status = 'pending'
             AND i.id <> %s AND (i.sender_id = %s OR i.receiver_id = %s)""",
        (team["event_id"], inv["id"], joiner_id, joiner_id))

    status = refresh_status(conn, team["id"])
    notify(conn, inv["sender_id"], "invitation_accepted",
           f"{me['name']} accepted your request for {team['name']}.", {"team_id": str(team["id"])})
    members = conn.execute("SELECT student_id FROM team_members WHERE team_id = %s", (team["id"],)).fetchall()
    for m in members:
        if m["student_id"] in (joiner_id, inv["sender_id"]):
            continue
        notify(conn, m["student_id"], "member_joined", f"{joiner['name']} joined {team['name']}.",
               {"team_id": str(team["id"])})
    if status == "full":
        for m in members:
            notify(conn, m["student_id"], "team_full", f"{team['name']} is now full.", {"team_id": str(team["id"])})
    audit(conn, me["id"], "invitation_accepted", {"invitation_id": str(inv["id"]), "team_id": str(team["id"])})
    return {"status": "accepted", "team_id": team["id"], "team_status": status}


@router.post("/{invitation_id}/withdraw")
def withdraw(invitation_id: UUID, me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    expire_old(conn)
    inv = conn.execute("SELECT * FROM invitations WHERE id = %s FOR UPDATE", (invitation_id,)).fetchone()
    if not inv or inv["sender_id"] != me["id"]:
        raise HTTPException(404, "Invitation not found")
    if inv["status"] != "pending":
        raise HTTPException(409, f"This request is already {inv['status']}")
    conn.execute("UPDATE invitations SET status = 'withdrawn', responded_at = now() WHERE id = %s", (inv["id"],))
    audit(conn, me["id"], "invitation_withdrawn", {"invitation_id": str(inv["id"])})
    return {"status": "withdrawn"}

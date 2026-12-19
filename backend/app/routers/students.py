"""Student profiles: create/update my profile, browse and view other students."""
from typing import Optional
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg import Connection

from app.auth import Identity, current_student, email_has_valid_format, get_identity
from app.db import get_conn
from app.schemas import ProfileIn
from app.services.audit import audit
from app.services.data import load_taxonomy
from app.services.profiles import (
    is_connected, own_profile, public_cards, replace_profile_children, visible_student_or_404,
)

router = APIRouter(prefix="/api/students", tags=["students"])


@router.post("/me", status_code=201)
def create_my_profile(body: ProfileIn, identity: Identity = Depends(get_identity),
                      conn: Connection = Depends(get_conn)):
    """Create a profile after validating the account e-mail address."""
    if not email_has_valid_format(identity.email):
        raise HTTPException(422, "Please enter a valid e-mail address")
    tax = load_taxonomy(conn)
    try:
        row = conn.execute(
            """INSERT INTO students (auth_user_id, name, email, college, email_verified, phone, bio,
                                     visibility, projects_count, competitions_count)
               VALUES (%s, %s, %s, %s, true, %s, %s, %s, %s, %s) RETURNING *""",
            (identity.auth_id, body.name, identity.email.lower(), body.college,
             body.phone, body.bio, body.visibility, body.projects_count, body.competitions_count),
        ).fetchone()
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "A profile already exists for this account or e-mail")
    replace_profile_children(conn, tax, row["id"], body)
    conn.execute("INSERT INTO notification_settings (student_id) VALUES (%s)", (row["id"],))
    audit(conn, row["id"], "profile_created")
    return own_profile(conn, row)


@router.get("/me")
def get_my_profile(me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    return own_profile(conn, me)


@router.put("/me")
def update_my_profile(body: ProfileIn, me: dict = Depends(current_student),
                      conn: Connection = Depends(get_conn)):
    tax = load_taxonomy(conn)
    row = conn.execute(
        """UPDATE students SET name = %s, college = %s, phone = %s, bio = %s, visibility = %s,
                  projects_count = %s, competitions_count = %s WHERE id = %s RETURNING *""",
        (body.name, body.college, body.phone, body.bio, body.visibility, body.projects_count,
         body.competitions_count, me["id"]),
    ).fetchone()
    replace_profile_children(conn, tax, me["id"], body)
    audit(conn, me["id"], "profile_updated")
    return own_profile(conn, row)


@router.get("")
def search_students(
    q: Optional[str] = Query(None, max_length=100, description="part of a name"),
    role_id: Optional[int] = None,
    skill_id: Optional[int] = None,
    interest: Optional[str] = Query(None, max_length=50, description="part of a profile interest"),
    college: Optional[str] = Query(None, max_length=150),
    weekdays: Optional[bool] = None,
    weekends: Optional[bool] = None,
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0),
    me: dict = Depends(current_student),
    conn: Connection = Depends(get_conn),
):
    """Browse students (the 'browse all' fallback). Only profiles set to 'everyone' appear here;
    hidden and event-only profiles, and blocked students, are never listed."""
    where = ["s.id <> %(me)s", "s.visibility = 'everyone'", "(s.email_verified OR s.is_sample)",
             """NOT EXISTS (SELECT 1 FROM blocks b WHERE (b.blocker_id = %(me)s AND b.blocked_id = s.id)
                             OR (b.blocker_id = s.id AND b.blocked_id = %(me)s))"""]
    params: dict = {"me": me["id"], "limit": limit, "offset": offset}
    if q:
        where.append("s.name ILIKE %(q)s")
        params["q"] = f"%{q}%"
    if college:
        where.append("s.college ILIKE %(college)s")
        params["college"] = f"%{college}%"
    if role_id is not None:
        where.append("""(EXISTS (SELECT 1 FROM student_preferred_roles pr
                                  WHERE pr.student_id = s.id AND pr.role_id = %(role_id)s)
                         OR EXISTS (SELECT 1 FROM student_skills ss JOIN skills k ON k.id = ss.skill_id
                                    WHERE ss.student_id = s.id AND k.role_id = %(role_id)s))""")
        params["role_id"] = role_id
    if skill_id is not None:
        where.append("EXISTS (SELECT 1 FROM student_skills ss WHERE ss.student_id = s.id AND ss.skill_id = %(skill_id)s)")
        params["skill_id"] = skill_id
    if interest and interest.strip():
        where.append(
            """EXISTS (SELECT 1 FROM unnest(COALESCE(p.interests, ARRAY[]::text[])) AS profile_interest(value)
                       WHERE profile_interest.value ILIKE %(interest)s)"""
        )
        params["interest"] = f"%{interest.strip()}%"
    if weekdays is not None:
        where.append("COALESCE(p.weekdays, false) = %(weekdays)s")
        params["weekdays"] = weekdays
    if weekends is not None:
        where.append("COALESCE(p.weekends, false) = %(weekends)s")
        params["weekends"] = weekends
    rows = conn.execute(
        f"""SELECT s.id FROM students s LEFT JOIN student_preferences p ON p.student_id = s.id
            WHERE {' AND '.join(where)} ORDER BY s.name LIMIT %(limit)s OFFSET %(offset)s""",
        params).fetchall()
    return {"results": public_cards(conn, [r["id"] for r in rows], viewer=me["id"]),
            "limit": limit, "offset": offset}


@router.get("/{student_id}")
def get_student(student_id: UUID, me: dict = Depends(current_student),
                conn: Connection = Depends(get_conn)):
    """Another student's public profile. Phone and e-mail appear only after a connection."""
    row = visible_student_or_404(conn, me["id"], student_id)
    card = public_cards(conn, [student_id], viewer=me["id"])[0]
    if student_id == me["id"] or is_connected(conn, me["id"], student_id):
        card["contact"] = {"email": row["email"], "phone": row["phone"]}
    else:
        card["contact"] = None
        card["contact_note"] = "Contact details are shared only after a connection is accepted."
    return card

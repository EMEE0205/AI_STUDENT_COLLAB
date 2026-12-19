"""Authentication helpers.

AUTH_MODE=supabase : verifies the Supabase Auth JWT sent as 'Authorization: Bearer <token>'.
AUTH_MODE=dev      : trusts the 'X-User-Id' header (a student id, or a new auth id for sign-up).
                     Use dev mode only on your own machine - never deploy it publicly.
"""
from dataclasses import dataclass
from typing import Optional
from uuid import UUID

import jwt
from fastapi import Depends, Header, HTTPException
from psycopg import Connection

from app.config import get_settings
from app.db import get_conn


@dataclass
class Identity:
    auth_id: UUID
    email: Optional[str]


def get_identity(
    authorization: Optional[str] = Header(default=None),
    x_user_id: Optional[str] = Header(default=None),
    x_user_email: Optional[str] = Header(default=None),
) -> Identity:
    settings = get_settings()

    if settings.auth_mode == "dev":
        if not x_user_id:
            raise HTTPException(401, "Dev mode: send an X-User-Id header")
        try:
            return Identity(UUID(x_user_id), x_user_email)
        except ValueError:
            raise HTTPException(401, "X-User-Id must be a valid UUID")

    # supabase mode
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Missing bearer token")
    token = authorization.split(" ", 1)[1].strip()
    if not settings.supabase_jwt_secret:
        raise HTTPException(500, "SUPABASE_JWT_SECRET is not configured")
    try:
        claims = jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            audience="authenticated",
        )
        return Identity(UUID(claims["sub"]), claims.get("email"))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, "Invalid or expired token")


def current_student(
    identity: Identity = Depends(get_identity),
    conn: Connection = Depends(get_conn),
) -> dict:
    """The logged-in student's row. 404 if the profile has not been created yet."""
    settings = get_settings()
    if settings.auth_mode == "dev":
        row = conn.execute(
            "SELECT * FROM students WHERE id = %s OR auth_user_id = %s",
            (identity.auth_id, identity.auth_id),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT * FROM students WHERE auth_user_id = %s", (identity.auth_id,)
        ).fetchone()
    if not row:
        raise HTTPException(404, "Profile not created yet. Call POST /api/students/me first.")
    return row


def email_has_valid_format(email: Optional[str]) -> bool:
    """Require a non-empty local part and a dotted domain with no empty labels."""
    if not email or email.count("@") != 1 or any(char.isspace() for char in email):
        return False
    local, domain = email.rsplit("@", 1)
    return bool(local and len(domain.split(".")) > 1 and all(domain.split(".")))

"""The ONLY place (with router.py) where the agent touches the existing application code.

Everything the tools need from the app is imported here once. The agent calls the app's own services and
route functions with the logged-in student's row, so every existing rule (visibility, blocks, team
membership, daily invitation limit, hidden profiles) applies to the agent exactly as it does to the web
pages. The agent has no database shortcuts around those rules.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from psycopg import Connection

from app.auth import Identity, current_student, get_identity
from app.config import Settings, get_settings
from app.db import get_conn
from app.routers import invitations as invitations_router
from app.routers import connections as connections_router
from app.routers import chats as chats_router
from app.routers import matching as matching_router
from app.routers import notifications as notifications_router
from app.routers import safety as safety_router
from app.routers import students as students_router
from app.routers import teams as teams_router
from app.routers import workspace as workspace_router
from app.schemas import (
    ChecklistItemCreate, ConnectionCreate, ConnectionRespond, InvitationCreate, InvitationRespond, LinkCreate,
    MatchRequest, NeededRolesUpdate, NotificationSettingsIn, ProfileIn, ReportIn, BlockIn, SkillMatchRequest,
    TaskCreate, TaskUpdate, TeamCreate,
)
from app.services import scoring
from app.services.audit import audit
from app.services.data import (
    get_event, load_candidates, load_taxonomy, required_skills_by_role, validate_role_ids,
)
from app.services.matching import run_matching
from app.services.profiles import (
    SAMPLE_LABEL, is_blocked, is_connected, own_profile, public_cards, visible_student_or_404,
)
from app.services.rate_limits import outbound_requests_today
from app.services.teams import get_team, member_count, require_lead, require_member, team_detail, team_gaps

__all__ = [n for n in dir() if not n.startswith("_")]


def http_error_text(exc: Exception) -> str:
    """Turn an HTTPException (or similar) into one plain sentence for the model and the student."""
    detail = getattr(exc, "detail", None)
    if isinstance(detail, str) and detail:
        return detail
    if isinstance(detail, list) and detail:
        return "; ".join(str(d.get("msg", d)) if isinstance(d, dict) else str(d) for d in detail)[:300]
    return str(exc)[:300] or "The request could not be completed."


def to_jsonable(value):
    return jsonable_encoder(value)

"""Audit log: who did what. Also used later to record AI-agent actions."""
from typing import Optional
from uuid import UUID

from psycopg import Connection
from psycopg.types.json import Jsonb


def audit(conn: Connection, student_id: Optional[UUID], action: str, detail: Optional[dict] = None) -> None:
    conn.execute(
        "INSERT INTO audit_log (student_id, action, detail) VALUES (%s, %s, %s)",
        (student_id, action, Jsonb(detail or {})),
    )

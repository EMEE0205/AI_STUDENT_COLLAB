"""Agent entries in the existing audit_log table (who did what, through the assistant)."""
from __future__ import annotations

import logging
from typing import Any, Optional

log = logging.getLogger("aceteamup.agent")


def audit_agent(pool: Any, student_id: Any, action: str, detail: Optional[dict] = None) -> None:
    """Best effort: a failed audit write must never break the student's request."""
    try:
        from app.agent.backend import audit
        with pool.connection() as conn:
            audit(conn, student_id, f"agent_{action}", detail or {})
    except Exception:       # noqa: BLE001
        log.exception("could not write the audit entry")

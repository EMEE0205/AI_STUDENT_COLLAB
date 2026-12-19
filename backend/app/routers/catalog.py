"""Fixed taxonomy: roles, skills, and what each skill level means."""
from typing import Optional

from fastapi import APIRouter, Depends
from psycopg import Connection

from app.config import get_settings
from app.db import get_conn

router = APIRouter(prefix="/api/catalog", tags=["catalog"])

LEVEL_MEANINGS = {
    "beginner": "Completed a tutorial or course",
    "intermediate": "Built at least one project",
    "advanced": "Built several projects or used the skill in a competition",
}


@router.get("/roles")
def roles(conn: Connection = Depends(get_conn)):
    return conn.execute("SELECT id, name, description FROM roles ORDER BY id").fetchall()


@router.get("/skills")
def skills(role_id: Optional[int] = None, conn: Connection = Depends(get_conn)):
    sql = ("SELECT s.id, s.name, s.role_id, r.name AS role, s.is_core FROM skills s "
           "JOIN roles r ON r.id = s.role_id")
    params: tuple = ()
    if role_id is not None:
        sql += " WHERE s.role_id = %s"
        params = (role_id,)
    return conn.execute(sql + " ORDER BY r.id, s.name", params).fetchall()


@router.get("/levels")
def levels():
    values = get_settings().level_values
    return [{"level": k, "meaning": LEVEL_MEANINGS[k], "value": values[k]} for k in LEVEL_MEANINGS]

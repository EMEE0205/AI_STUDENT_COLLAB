"""PostgreSQL connection pool (psycopg 3) and a FastAPI dependency."""
from typing import Iterator

from fastapi import Request
from psycopg import Connection
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import get_settings


def create_pool() -> ConnectionPool:
    settings = get_settings()
    pool = ConnectionPool(
        conninfo=settings.database_url,
        min_size=1,
        max_size=10,
        kwargs={"row_factory": dict_row},
        open=False,
    )
    pool.open(wait=True, timeout=15)
    return pool


def get_conn(request: Request) -> Iterator[Connection]:
    """One transaction per request: commits on success, rolls back on any error."""
    with request.app.state.pool.connection() as conn:
        yield conn

"""Test setup for the API tests.

The API tests need a PostgreSQL database and are skipped when TEST_DATABASE_URL is not set.
WARNING: the database named in TEST_DATABASE_URL is wiped and rebuilt before every test.
Its name must contain 'test' as a safety check.
"""
import os
from pathlib import Path

import psycopg
import pytest

ROOT = Path(__file__).resolve().parent.parent
TEST_URL = os.environ.get("TEST_DATABASE_URL")

if TEST_URL:
    os.environ["DATABASE_URL"] = TEST_URL
os.environ["AUTH_MODE"] = "dev"
os.environ["MAX_INVITES_PER_DAY"] = "3"


def _reset_database() -> None:
    dbname = TEST_URL.split("?")[0].rsplit("/", 1)[-1]
    assert "test" in dbname, "Refusing to wipe a database whose name does not contain 'test'"
    with psycopg.connect(TEST_URL, autocommit=True) as conn:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
        conn.execute((ROOT / "db" / "schema.sql").read_text())
        conn.execute((ROOT / "db" / "seed.sql").read_text())


@pytest.fixture
def client():
    if not TEST_URL:
        pytest.skip("Set TEST_DATABASE_URL to run the API tests")
    _reset_database()
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        yield c

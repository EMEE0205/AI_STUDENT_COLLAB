"""ACE TeamUp backend - FastAPI application entry point.

Run locally:  uvicorn app.main:app --reload
API docs:     http://localhost:8000/docs
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.agent.router import router as agent_router
from app.config import get_settings
from app.db import create_pool
from app.routers import (
    catalog, chats, connections, events, invitations, matching, notifications, safety, students, teams, workspace,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.pool = create_pool()
    try:
        yield
    finally:
        app.state.pool.close()


app = FastAPI(
    title="ACE TeamUp API",
    description=("Proposed AI Team Finder and Collaboration feature for AllCollegeEvent.com. "
                 "Independent prototype: no ACE API or database access is assumed. "
                 "Demo data is labelled as sample data."),
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in (catalog, events, students, matching, teams, workspace, invitations, connections, chats, notifications, safety):
    app.include_router(module.router)
app.include_router(agent_router)


@app.get("/health", tags=["system"])
def health():
    with app.state.pool.connection() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok", "auth_mode": get_settings().auth_mode}

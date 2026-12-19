"""My teams, skill gaps and the workspace (tasks and links). Contact details are removed."""
from __future__ import annotations

from app.agent import backend as app
from app.agent.models import ToolSpec
from app.agent.tools._common import UUID_ARG, resolve_team, schema

TEAM_ARGS = {"team_id": UUID_ARG, "team_name": {"type": "string", "maxLength": 80}}


def my_teams(ctx, conn, a):
    rows = conn.execute("""SELECT t.id FROM teams t JOIN team_members tm ON tm.team_id = t.id
                           WHERE tm.student_id = %s ORDER BY t.created_at DESC""", (ctx.me["id"],)).fetchall()
    out = []
    for r in rows:
        d = app.team_detail(conn, r["id"], ctx.settings)
        t = d["team"]
        out.append({"team_id": str(t["id"]), "name": t["name"], "event": t["event_name"], "status": t["status"],
                    "slots_filled": t["slots_filled"], "slots_open": t["slots_open"], "max_size": t["max_size"],
                    "missing_roles": d["skill_gap"]["missing_roles"], "gap_summary": d["skill_gap"]["summary"],
                    "i_am_lead": any(m["is_lead"] and m["student_id"] == ctx.me["id"] for m in d["members"])})
    return {"teams": out, "count": len(out), "_summary": f"{len(out)} of your teams (read live)"}


def team_gaps(ctx, conn, a):
    team = resolve_team(ctx, conn, a.get("team_id"), a.get("team_name"))
    g = app.team_gaps(conn, team["id"], ctx.settings)
    return {"team": team["name"], "event": team["event_name"], "slots": g["slots"],
            "missing_roles": g["missing_roles"], "weak_or_missing_skills": g["weak_or_missing_skills"],
            "roles": g["roles"], "summary": g["summary"],
            "counts": {"missing_roles": len(g["missing_roles"]), "weak_or_missing_skills": len(g["weak_or_missing_skills"])},
            "_caveats": ["A skill counts as covered when someone in the team has at least intermediate level. "
                         "Levels are self-declared."],
            "_summary": f"Skill gap of the team {team['name']} (calculated live)"}


def get_workspace(ctx, conn, a):
    team = resolve_team(ctx, conn, a.get("team_id"), a.get("team_name"))
    d = app.team_detail(conn, team["id"], ctx.settings)     # members' contacts are removed by the sanitiser
    return {"team": d["team"],
            "members": [{"student_id": str(m["student_id"]), "name": m["name"], "role": m["role"],
                         "is_lead": m["is_lead"]} for m in d["members"]],
            "needed_roles": [r["name"] for r in d["needed_roles"]],
            "tasks": [{"task_id": str(t["id"]), "title": t["title"], "status": t["status"],
                       "owner": t["owner_name"]} for t in d["tasks"]],
            "task_counts": {s: sum(1 for t in d["tasks"] if t["status"] == s) for s in ("todo", "in_progress", "done")},
            "links": [{"link_id": str(l["id"]), "label": l["label"], "url": l["url"]} for l in d["links"]],
            "_summary": f"Workspace of {team['name']}: {len(d['tasks'])} tasks, {len(d['links'])} links"}


SPECS = [
    ToolSpec("my_teams", "The student's teams with open slots, missing roles and whether they are the lead.",
             schema({}), my_teams, label="Reading your teams"),
    ToolSpec("team_gaps", "Skill gaps of one of the student's teams: unfilled roles and weak or missing skills. "
             "Without arguments it uses the team the student has open or their only team.",
             schema(TEAM_ARGS), team_gaps, label="Checking skill gaps"),
    ToolSpec("get_workspace", "A team's members (names and roles), tasks with status and owners, and links.",
             schema(TEAM_ARGS), get_workspace, label="Reading the workspace"),
]

"""Checklist summaries for a team. Shared note bodies are intentionally inaccessible to the agent."""
from __future__ import annotations

from app.agent import backend as app
from app.agent.models import ToolSpec
from app.agent.tools._common import UUID_ARG, resolve_team, schema


def get_team_checklists(ctx, conn, a):
    team = resolve_team(ctx, conn, a.get("team_id"), a.get("team_name"))
    rows = conn.execute(
        """SELECT c.id, c.title FROM checklists c
           WHERE c.team_id = %s ORDER BY c.created_at, c.id""",
        (team["id"],),
    ).fetchall()
    checklists = []
    for row in rows:
        items = conn.execute(
            """SELECT i.id, i.text, i.done, i.due_date, assigned.name AS assignee_name,
                      ticked.name AS done_by_name
               FROM checklist_items i
               LEFT JOIN students assigned ON assigned.id = i.assignee_id
               LEFT JOIN students ticked ON ticked.id = i.done_by
               WHERE i.checklist_id = %s ORDER BY i.position, i.created_at, i.id""",
            (row["id"],),
        ).fetchall()
        checklists.append({
            "checklist_id": str(row["id"]),
            "title": row["title"],
            "progress": {"done": sum(1 for item in items if item["done"]), "total": len(items)},
            "items": [{
                "item_id": str(item["id"]), "text": item["text"], "done": item["done"],
                "assignee": item["assignee_name"], "due_date": item["due_date"],
                "done_by": item["done_by_name"],
            } for item in items],
        })
    return {"team": team["name"], "checklists": checklists,
            "_summary": f"{len(checklists)} checklists for {team['name']}; shared note contents are not available"}


SPECS = [
    ToolSpec("get_team_checklists", "Read a team checklist's titles, items and progress. Shared note contents are never available.",
             schema({"team_id": UUID_ARG, "team_name": {"type": "string", "maxLength": 80}}),
             get_team_checklists, label="Reading team checklists"),
]

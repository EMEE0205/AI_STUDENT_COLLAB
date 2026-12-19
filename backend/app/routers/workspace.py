"""Shared team checklists, notes, and activity feed."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from psycopg import Connection

from app.auth import current_student
from app.db import get_conn
from app.schemas import ChecklistCreate, ChecklistItemCreate, ChecklistItemUpdate, TeamNoteCreate, TeamNoteUpdate
from app.services.notify import notify
from app.services.teams import get_team, record_activity, require_lead, require_member

router = APIRouter(prefix="/api/teams", tags=["team workspace"])


def _checklist(conn: Connection, team_id: UUID, checklist_id: UUID) -> dict:
    row = conn.execute(
        "SELECT * FROM checklists WHERE id = %s AND team_id = %s",
        (checklist_id, team_id),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Checklist not found")
    return row


def _item(conn: Connection, checklist_id: UUID, item_id: UUID) -> dict:
    row = conn.execute(
        "SELECT * FROM checklist_items WHERE id = %s AND checklist_id = %s",
        (item_id, checklist_id),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Checklist item not found")
    return row


def _checklist_items(conn: Connection, checklist_id: UUID) -> list[dict]:
    return conn.execute(
        """SELECT i.id, i.text, i.done, i.done_by, i.done_at, i.assignee_id, i.due_date, i.position,
                  ticked.name AS done_by_name, assigned.name AS assignee_name
           FROM checklist_items i
           LEFT JOIN students ticked ON ticked.id = i.done_by
           LEFT JOIN students assigned ON assigned.id = i.assignee_id
           WHERE i.checklist_id = %s ORDER BY i.position, i.created_at, i.id""",
        (checklist_id,),
    ).fetchall()


@router.get("/{team_id}/checklists")
def list_checklists(team_id: UUID, me: dict = Depends(current_student),
                    conn: Connection = Depends(get_conn)):
    require_member(conn, team_id, me["id"])
    rows = conn.execute(
        "SELECT id, title, created_at, updated_at FROM checklists WHERE team_id = %s ORDER BY created_at, id",
        (team_id,),
    ).fetchall()
    result = []
    for row in rows:
        items = _checklist_items(conn, row["id"])
        result.append({
            **row,
            "items": items,
            "progress": {"done": sum(1 for item in items if item["done"]), "total": len(items)},
        })
    return result


@router.post("/{team_id}/checklists", status_code=201)
def create_checklist(team_id: UUID, body: ChecklistCreate, me: dict = Depends(current_student),
                     conn: Connection = Depends(get_conn)):
    require_member(conn, team_id, me["id"])
    row = conn.execute(
        "INSERT INTO checklists (team_id, title) VALUES (%s, %s) RETURNING id, title, created_at, updated_at",
        (team_id, body.title),
    ).fetchone()
    record_activity(conn, team_id, me["id"], "checklist_created",
                    f"Created checklist “{body.title}”.", "checklist", row["id"])
    return {**row, "items": [], "progress": {"done": 0, "total": 0}}


@router.patch("/{team_id}/checklists/{checklist_id}")
def rename_checklist(team_id: UUID, checklist_id: UUID, body: ChecklistCreate,
                     me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    require_member(conn, team_id, me["id"])
    existing = _checklist(conn, team_id, checklist_id)
    row = conn.execute(
        """UPDATE checklists SET title = %s, updated_at = now()
           WHERE id = %s RETURNING id, title, created_at, updated_at""",
        (body.title, checklist_id),
    ).fetchone()
    record_activity(conn, team_id, me["id"], "checklist_renamed",
                    f"Renamed checklist “{existing['title']}” to “{body.title}”.", "checklist", checklist_id)
    return row


@router.delete("/{team_id}/checklists/{checklist_id}", status_code=204)
def delete_checklist(team_id: UUID, checklist_id: UUID, me: dict = Depends(current_student),
                     conn: Connection = Depends(get_conn)):
    require_lead(conn, team_id, me["id"])
    row = _checklist(conn, team_id, checklist_id)
    record_activity(conn, team_id, me["id"], "checklist_deleted",
                    f"Deleted checklist “{row['title']}”.", "checklist", checklist_id)
    conn.execute("DELETE FROM checklists WHERE id = %s", (checklist_id,))


@router.post("/{team_id}/checklists/{checklist_id}/items", status_code=201)
def add_checklist_item(team_id: UUID, checklist_id: UUID, body: ChecklistItemCreate,
                       me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    require_member(conn, team_id, me["id"])
    _checklist(conn, team_id, checklist_id)
    if body.assignee_id:
        require_member(conn, team_id, body.assignee_id)
    position = conn.execute(
        "SELECT COALESCE(max(position) + 1, 0) AS position FROM checklist_items WHERE checklist_id = %s",
        (checklist_id,),
    ).fetchone()["position"]
    row = conn.execute(
        """INSERT INTO checklist_items (checklist_id, text, assignee_id, due_date, position)
           VALUES (%s, %s, %s, %s, %s) RETURNING id, text, done, done_by, done_at, assignee_id, due_date, position""",
        (checklist_id, body.text, body.assignee_id, body.due_date, position),
    ).fetchone()
    record_activity(conn, team_id, me["id"], "checklist_item_added",
                    f"Added checklist item “{body.text}”.", "checklist_item", row["id"])
    if body.assignee_id:
        team = get_team(conn, team_id)
        notify(conn, body.assignee_id, "checklist_item_assigned",
               f"{me['name']} assigned you “{body.text}” in {team['name']}.",
               {"team_id": str(team_id), "checklist_id": str(checklist_id),
                "item_id": str(row["id"]), "route": f"/teams/{team_id}"})
    return row


@router.patch("/{team_id}/checklists/{checklist_id}/items/{item_id}")
def update_checklist_item(team_id: UUID, checklist_id: UUID, item_id: UUID,
                          body: ChecklistItemUpdate, me: dict = Depends(current_student),
                          conn: Connection = Depends(get_conn)):
    require_member(conn, team_id, me["id"])
    _checklist(conn, team_id, checklist_id)
    item = _item(conn, checklist_id, item_id)
    fields = body.model_fields_set
    text = body.text if "text" in fields else item["text"]
    assignee_id = body.assignee_id if "assignee_id" in fields else item["assignee_id"]
    due_date = body.due_date if "due_date" in fields else item["due_date"]
    position = body.position if "position" in fields else item["position"]
    done = body.done if "done" in fields else item["done"]
    done_changed = "done" in fields
    done_by = (me["id"] if done else None) if done_changed else item["done_by"]
    if "position" in fields:
        max_position = conn.execute(
            "SELECT COALESCE(max(position), 0) AS position FROM checklist_items WHERE checklist_id = %s",
            (checklist_id,),
        ).fetchone()["position"]
        position = min(position, max_position)
        if position < item["position"]:
            conn.execute(
                """UPDATE checklist_items SET position = position + 1
                   WHERE checklist_id = %s AND id <> %s AND position >= %s AND position < %s""",
                (checklist_id, item_id, position, item["position"]),
            )
        elif position > item["position"]:
            conn.execute(
                """UPDATE checklist_items SET position = position - 1
                   WHERE checklist_id = %s AND id <> %s AND position > %s AND position <= %s""",
                (checklist_id, item_id, item["position"], position),
            )
    if assignee_id:
        require_member(conn, team_id, assignee_id)
    row = conn.execute(
        """UPDATE checklist_items
           SET text = %s, done = %s,
               done_by = CASE WHEN %s THEN %s ELSE done_by END,
               done_at = CASE WHEN %s THEN CASE WHEN %s THEN now() ELSE NULL END ELSE done_at END,
               assignee_id = %s,
               due_date = %s, position = %s
           WHERE id = %s
           RETURNING id, text, done, done_by, done_at, assignee_id, due_date, position""",
        (text, done, done_changed, done_by, done_changed, done, assignee_id, due_date, position, item_id),
    ).fetchone()
    action = "checklist_item_completed" if done and not item["done"] else (
        "checklist_item_reopened" if not done and item["done"] else "checklist_item_updated"
    )
    record_activity(conn, team_id, me["id"], action,
                    f"{'Completed' if done and not item['done'] else 'Updated'} checklist item “{text}”.",
                    "checklist_item", item_id)
    if assignee_id and assignee_id != item["assignee_id"]:
        team = get_team(conn, team_id)
        notify(conn, assignee_id, "checklist_item_assigned",
               f"{me['name']} assigned you “{text}” in {team['name']}.",
               {"team_id": str(team_id), "checklist_id": str(checklist_id),
                "item_id": str(item_id), "route": f"/teams/{team_id}"})
    return row


@router.delete("/{team_id}/checklists/{checklist_id}/items/{item_id}", status_code=204)
def delete_checklist_item(team_id: UUID, checklist_id: UUID, item_id: UUID,
                          me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    require_member(conn, team_id, me["id"])
    _checklist(conn, team_id, checklist_id)
    item = _item(conn, checklist_id, item_id)
    conn.execute("DELETE FROM checklist_items WHERE id = %s", (item_id,))
    record_activity(conn, team_id, me["id"], "checklist_item_deleted",
                    f"Deleted checklist item “{item['text']}”.", "checklist_item", item_id)


@router.get("/{team_id}/notes")
def list_notes(team_id: UUID, me: dict = Depends(current_student),
               conn: Connection = Depends(get_conn)):
    require_member(conn, team_id, me["id"])
    return conn.execute(
        """SELECT n.id, n.title, n.body, n.version, n.updated_by, n.updated_at,
                  s.name AS updated_by_name
           FROM team_notes n LEFT JOIN students s ON s.id = n.updated_by
           WHERE n.team_id = %s ORDER BY n.updated_at DESC, n.id""",
        (team_id,),
    ).fetchall()


@router.post("/{team_id}/notes", status_code=201)
def create_note(team_id: UUID, body: TeamNoteCreate, me: dict = Depends(current_student),
                conn: Connection = Depends(get_conn)):
    require_member(conn, team_id, me["id"])
    row = conn.execute(
        """INSERT INTO team_notes (team_id, title, body, updated_by)
           VALUES (%s, %s, %s, %s)
           RETURNING id, title, body, version, updated_by, updated_at""",
        (team_id, body.title, body.body, me["id"]),
    ).fetchone()
    record_activity(conn, team_id, me["id"], "note_created",
                    f"Created note “{body.title}”.", "note", row["id"])
    return {**row, "updated_by_name": me["name"]}


@router.patch("/{team_id}/notes/{note_id}")
def update_note(team_id: UUID, note_id: UUID, body: TeamNoteUpdate,
                me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    require_member(conn, team_id, me["id"])
    updated = conn.execute(
        """UPDATE team_notes SET title = %s, body = %s, version = version + 1,
                  updated_by = %s, updated_at = now()
           WHERE id = %s AND team_id = %s AND version = %s
           RETURNING id, title, body, version, updated_by, updated_at""",
        (body.title, body.body, me["id"], note_id, team_id, body.version),
    ).fetchone()
    if not updated:
        latest = conn.execute(
            """SELECT n.id, n.title, n.body, n.version, n.updated_by, n.updated_at,
                      s.name AS updated_by_name
               FROM team_notes n LEFT JOIN students s ON s.id = n.updated_by
               WHERE n.id = %s AND n.team_id = %s""",
            (note_id, team_id),
        ).fetchone()
        if not latest:
            raise HTTPException(404, "Note not found")
        raise HTTPException(409, detail={
            "message": "Someone else edited this note. Review and merge before saving.",
            "latest": jsonable_encoder(latest),
        })
    record_activity(conn, team_id, me["id"], "note_updated",
                    f"Updated note “{updated['title']}”.", "note", note_id)
    return {**updated, "updated_by_name": me["name"]}


@router.delete("/{team_id}/notes/{note_id}", status_code=204)
def delete_note(team_id: UUID, note_id: UUID, me: dict = Depends(current_student),
                conn: Connection = Depends(get_conn)):
    require_lead(conn, team_id, me["id"])
    note = conn.execute(
        "SELECT id, title FROM team_notes WHERE id = %s AND team_id = %s",
        (note_id, team_id),
    ).fetchone()
    if not note:
        raise HTTPException(404, "Note not found")
    record_activity(conn, team_id, me["id"], "note_deleted",
                    f"Deleted note “{note['title']}”.", "note", note_id)
    conn.execute("DELETE FROM team_notes WHERE id = %s", (note_id,))


@router.get("/{team_id}/activity")
def list_activity(team_id: UUID, limit: int = Query(50, ge=1, le=100),
                  me: dict = Depends(current_student), conn: Connection = Depends(get_conn)):
    require_member(conn, team_id, me["id"])
    return conn.execute(
        """SELECT a.id, a.action, a.summary, a.entity_type, a.entity_id, a.created_at,
                  a.actor_id, s.name AS actor_name
           FROM team_activity a LEFT JOIN students s ON s.id = a.actor_id
           WHERE a.team_id = %s ORDER BY a.created_at DESC, a.id DESC LIMIT %s""",
        (team_id, limit),
    ).fetchall()

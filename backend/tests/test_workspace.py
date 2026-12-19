"""Shared team checklist, note, and activity API tests."""
from tests.test_api import ARJUN, KIRAN, MEERA, PRIYA, TEAM, as_user


def create_checklist(client, user=PRIYA, title="Launch plan"):
    return client.post(f"/api/teams/{TEAM}/checklists", headers=as_user(user),
                       json={"title": title})


def test_checklist_progress_tick_attribution_assignment_and_reorder(client):
    checklist = create_checklist(client)
    assert checklist.status_code == 201, checklist.text
    cid = checklist.json()["id"]
    first = client.post(f"/api/teams/{TEAM}/checklists/{cid}/items", headers=as_user(PRIYA),
                        json={"text": "Draft the outline", "assignee_id": MEERA, "due_date": "2027-01-03"})
    second = client.post(f"/api/teams/{TEAM}/checklists/{cid}/items", headers=as_user(ARJUN),
                         json={"text": "Review the slides"})
    assert first.status_code == second.status_code == 201
    assert client.get("/api/notifications", headers=as_user(MEERA)).json()["notifications"][0]["type"] == "checklist_item_assigned"

    checked = client.patch(f"/api/teams/{TEAM}/checklists/{cid}/items/{first.json()['id']}",
                           headers=as_user(ARJUN), json={"done": True})
    assert checked.status_code == 200 and checked.json()["done_by"] == ARJUN
    assert checked.json()["done_at"] is not None
    moved = client.patch(f"/api/teams/{TEAM}/checklists/{cid}/items/{second.json()['id']}",
                         headers=as_user(PRIYA), json={"position": 0})
    assert moved.status_code == 200

    data = next(row for row in client.get(f"/api/teams/{TEAM}/checklists", headers=as_user(PRIYA)).json()
                if row["id"] == cid)
    assert data["progress"] == {"done": 1, "total": 2}
    assert data["items"][0]["text"] == "Review the slides"
    attributed = next(item for item in data["items"] if item["id"] == first.json()["id"])
    assert attributed["done_by_name"] == "Arjun Kumar"
    assert attributed["assignee_name"] == "Meera Nair"

    reopened = client.patch(f"/api/teams/{TEAM}/checklists/{cid}/items/{first.json()['id']}",
                            headers=as_user(PRIYA), json={"done": False})
    assert reopened.json()["done_by"] is None and reopened.json()["done_at"] is None


def test_checklist_and_note_permissions_are_enforced_by_api(client):
    checklist = create_checklist(client).json()
    cid = checklist["id"]
    assert client.get(f"/api/teams/{TEAM}/checklists", headers=as_user(KIRAN)).status_code == 404
    assert client.post(f"/api/teams/{TEAM}/checklists/{cid}/items", headers=as_user(PRIYA),
                       json={"text": "Invalid assignee", "assignee_id": KIRAN}).status_code == 404
    assert client.delete(f"/api/teams/{TEAM}/checklists/{cid}", headers=as_user(PRIYA)).status_code == 403
    assert client.delete(f"/api/teams/{TEAM}/checklists/{cid}", headers=as_user(ARJUN)).status_code == 204

    note = client.post(f"/api/teams/{TEAM}/notes", headers=as_user(PRIYA),
                       json={"title": "Decisions", "body": "Initial"}).json()
    assert client.patch(f"/api/teams/{TEAM}/notes/{note['id']}", headers=as_user(KIRAN),
                        json={"title": "Changed", "body": "Not allowed", "version": note["version"]}).status_code == 404
    assert client.delete(f"/api/teams/{TEAM}/notes/{note['id']}", headers=as_user(PRIYA)).status_code == 403
    assert client.delete(f"/api/teams/{TEAM}/notes/{note['id']}", headers=as_user(ARJUN)).status_code == 204


def test_note_optimistic_concurrency_returns_latest_version(client):
    created = client.post(f"/api/teams/{TEAM}/notes", headers=as_user(PRIYA),
                          json={"title": "Meeting", "body": "First draft"})
    assert created.status_code == 201
    note = created.json()

    saved = client.patch(f"/api/teams/{TEAM}/notes/{note['id']}", headers=as_user(MEERA),
                         json={"title": "Meeting", "body": "Updated by Meera", "version": note["version"]})
    assert saved.status_code == 200 and saved.json()["version"] == note["version"] + 1
    assert saved.json()["updated_by_name"] == "Meera Nair"

    conflict = client.patch(f"/api/teams/{TEAM}/notes/{note['id']}", headers=as_user(PRIYA),
                            json={"title": "Meeting", "body": "Stale edit", "version": note["version"]})
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["latest"]["body"] == "Updated by Meera"
    assert conflict.json()["detail"]["latest"]["version"] == saved.json()["version"]
    notes = client.get(f"/api/teams/{TEAM}/notes", headers=as_user(PRIYA)).json()
    assert next(row for row in notes if row["id"] == note["id"])["body"] == "Updated by Meera"


def test_activity_feed_is_member_only_and_records_workspace_changes(client):
    checklist = create_checklist(client)
    cid = checklist.json()["id"]
    item = client.post(f"/api/teams/{TEAM}/checklists/{cid}/items", headers=as_user(PRIYA),
                       json={"text": "Write introduction"}).json()
    client.patch(f"/api/teams/{TEAM}/checklists/{cid}/items/{item['id']}",
                 headers=as_user(PRIYA), json={"done": True})
    client.post(f"/api/teams/{TEAM}/notes", headers=as_user(ARJUN),
                json={"title": "Notes", "body": "Project start"})
    activity = client.get(f"/api/teams/{TEAM}/activity", headers=as_user(PRIYA)).json()
    summaries = [row["summary"] for row in activity]
    assert any("checklist" in summary.lower() for summary in summaries)
    assert any("introduction" in summary for summary in summaries)
    assert any("note" in summary.lower() for summary in summaries)
    assert client.get(f"/api/teams/{TEAM}/activity", headers=as_user(KIRAN)).status_code == 404

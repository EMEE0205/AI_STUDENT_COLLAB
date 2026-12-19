"""Chat membership, privacy, polling, moderation, and rate-limit tests."""
from tests.test_api import ARJUN, DIVYA, KIRAN, TEAM, as_user


def connect(client, requester=ARJUN, addressee=DIVYA):
    row = client.post("/api/connections", headers=as_user(requester),
                      json={"addressee_id": addressee}).json()
    accepted = client.post(f"/api/connections/{row['id']}/respond", headers=as_user(addressee),
                           json={"accept": True})
    assert accepted.status_code == 200
    return row


def direct_chat(client, student_id=ARJUN, other=DIVYA):
    rows = client.get("/api/chats", headers=as_user(student_id)).json()
    return next(row for row in rows if row["kind"] == "direct" and row["other_student"]["id"] == other)


def test_team_chat_is_created_for_members_and_removed_members_lose_access(client):
    rows = client.get("/api/chats", headers=as_user(ARJUN)).json()
    team_chat = next(row for row in rows if row["kind"] == "team" and row["team_id"] == TEAM)
    assert team_chat["can_send"] is True
    assert client.post(f"/api/chats/{team_chat['id']}/messages", headers=as_user(ARJUN),
                       json={"body": "Hello team"}).status_code == 201
    assert client.get(f"/api/chats/{team_chat['id']}/messages", headers=as_user(KIRAN)).status_code == 404

    assert client.post(f"/api/teams/{TEAM}/leave", headers=as_user(ARJUN)).status_code == 200
    assert client.get(f"/api/chats/{team_chat['id']}/messages", headers=as_user(ARJUN)).status_code == 404


def test_direct_chat_requires_connection_and_supports_unread_and_cursor(client):
    assert not [row for row in client.get("/api/chats", headers=as_user(ARJUN)).json()
                if row["kind"] == "direct"]
    connection = connect(client)
    chat = direct_chat(client)
    first = client.post(f"/api/chats/{chat['id']}/messages", headers=as_user(ARJUN),
                        json={"body": "Hello\r\nthere\x01"}).json()
    second = client.post(f"/api/chats/{chat['id']}/messages", headers=as_user(DIVYA),
                         json={"body": "Hi!"}).json()
    assert first["body"] == "Hello\nthere"
    assert client.get("/api/chats", headers=as_user(DIVYA)).json()[0]["unread_count"] == 1

    after_first = client.get(f"/api/chats/{chat['id']}/messages?after={first['id']}",
                             headers=as_user(ARJUN))
    assert after_first.status_code == 200
    assert [message["id"] for message in after_first.json()] == [second["id"]]
    assert client.get(f"/api/chats/{chat['id']}/messages?after=00000000-0000-0000-0000-000000000000",
                      headers=as_user(ARJUN)).status_code == 404
    assert client.post(f"/api/chats/{chat['id']}/read", headers=as_user(DIVYA)).status_code == 204
    assert client.get("/api/chats", headers=as_user(DIVYA)).json()[0]["unread_count"] == 0
    assert client.get(f"/api/chats/{chat['id']}/messages", headers=as_user(KIRAN)).status_code == 404
    assert connection["id"] == chat["connection_id"]


def test_disconnected_chat_is_read_only_and_block_closes_access(client):
    connect(client)
    chat = direct_chat(client)
    message = client.post(f"/api/chats/{chat['id']}/messages", headers=as_user(ARJUN),
                          json={"body": "Before disconnect"}).json()
    assert client.delete(f"/api/connections/{chat['connection_id']}", headers=as_user(ARJUN)).status_code == 204
    assert client.get(f"/api/chats/{chat['id']}/messages", headers=as_user(DIVYA)).status_code == 200
    assert client.post(f"/api/chats/{chat['id']}/messages", headers=as_user(DIVYA),
                       json={"body": "After disconnect"}).status_code == 403
    assert client.get(f"/api/chats/{chat['id']}/messages", headers=as_user(KIRAN)).status_code == 404

    connect(client)
    chat = direct_chat(client)
    assert client.post("/api/safety/block", headers=as_user(ARJUN),
                       json={"student_id": DIVYA}).status_code == 201
    assert client.get(f"/api/chats/{chat['id']}/messages", headers=as_user(ARJUN)).status_code == 404
    assert client.get(f"/api/chats/{chat['id']}/messages", headers=as_user(DIVYA)).status_code == 404


def test_message_delete_is_own_only_and_report_uses_reports_table(client):
    connect(client)
    chat = direct_chat(client)
    message = client.post(f"/api/chats/{chat['id']}/messages", headers=as_user(ARJUN),
                          json={"body": "Please review this"}).json()
    assert client.delete(f"/api/messages/{message['id']}", headers=as_user(DIVYA)).status_code == 403
    report = client.post(f"/api/messages/{message['id']}/report", headers=as_user(DIVYA),
                         json={"reason": "spam", "details": "Unwanted message"})
    assert report.status_code == 201
    deleted = client.delete(f"/api/messages/{message['id']}", headers=as_user(ARJUN))
    assert deleted.status_code == 204
    visible = client.get(f"/api/chats/{chat['id']}/messages", headers=as_user(DIVYA)).json()
    assert visible[0]["deleted"] is True and visible[0]["body"] is None


def test_message_validation_and_per_sender_rate_limit(client):
    connect(client)
    chat = direct_chat(client)
    assert client.post(f"/api/chats/{chat['id']}/messages", headers=as_user(ARJUN),
                       json={"body": " \x01 "}).status_code == 422
    assert client.post(f"/api/chats/{chat['id']}/messages", headers=as_user(ARJUN),
                       json={"body": "x" * 1001}).status_code == 422
    results = [
        client.post(f"/api/chats/{chat['id']}/messages", headers=as_user(ARJUN),
                    json={"body": f"Message {i}"}).status_code
        for i in range(31)
    ]
    assert results[:30] == [201] * 30
    assert results[30] == 429

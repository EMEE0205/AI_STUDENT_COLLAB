"""Student connection request rules and privacy behavior."""
import psycopg

from tests.conftest import TEST_URL
from tests.test_api import (
    ARJUN, DIVYA, FARHAN, KIRAN, LAKSHMI, NISHA, RAVI_HIDDEN, SNEHA, TEAM, VIKRAM, as_user,
)


def send(client, requester=ARJUN, addressee=DIVYA, message=None):
    return client.post(
        "/api/connections",
        headers=as_user(requester),
        json={"addressee_id": addressee, "message": message},
    )


def test_request_accept_disconnect_and_contact_privacy(client):
    request = send(client, message="  Hi, let's work together.  ")
    assert request.status_code == 201, request.text
    data = request.json()
    assert data["message"] == "Hi, let's work together."
    assert client.get("/api/students/" + DIVYA, headers=as_user(ARJUN)).json()["connection_status"] == "pending_sent"
    assert client.get("/api/students/" + ARJUN, headers=as_user(DIVYA)).json()["connection_status"] == "pending_received"

    notifications = client.get("/api/notifications", headers=as_user(DIVYA)).json()["notifications"]
    assert notifications[0]["type"] == "connection_request_received"
    assert notifications[0]["data"]["connection_id"] == data["id"]
    assert client.post(f"/api/connections/{data['id']}/respond", json={"accept": True},
                       headers=as_user(ARJUN)).status_code == 404

    accepted = client.post(f"/api/connections/{data['id']}/respond", json={"accept": True},
                           headers=as_user(DIVYA))
    assert accepted.status_code == 200 and accepted.json()["status"] == "accepted"
    assert client.get("/api/students/" + DIVYA, headers=as_user(ARJUN)).json()["connection_status"] == "connected"
    profile = client.get("/api/students/" + DIVYA, headers=as_user(ARJUN)).json()
    assert profile["contact"]["email"] == "divya@sample-b.ac.in"
    assert client.get("/api/notifications", headers=as_user(ARJUN)).json()["notifications"][0]["type"] == "connection_request_accepted"
    assert client.get("/api/connections?status=accepted", headers=as_user(ARJUN)).json()[0]["other_id"] == DIVYA

    assert client.delete(f"/api/connections/{data['id']}", headers=as_user(DIVYA)).status_code == 204
    assert client.get("/api/students/" + DIVYA, headers=as_user(ARJUN)).json()["connection_status"] == "none"
    assert client.get("/api/students/" + DIVYA, headers=as_user(ARJUN)).json()["contact"] is None


def test_self_hidden_and_blocked_targets_are_rejected(client):
    assert send(client, ARJUN, ARJUN).status_code == 422
    assert send(client, ARJUN, RAVI_HIDDEN).status_code == 404
    assert client.post("/api/safety/block", headers=as_user(ARJUN),
                       json={"student_id": VIKRAM}).status_code == 201
    assert send(client, ARJUN, VIKRAM).status_code == 404
    assert send(client, VIKRAM, ARJUN).status_code == 404


def test_pending_request_cannot_be_duplicated_and_only_parties_may_act(client):
    row = send(client).json()
    assert send(client).status_code == 409
    assert client.get("/api/connections", headers=as_user(KIRAN)).json() == []
    assert client.post(f"/api/connections/{row['id']}/respond", json={"accept": False},
                       headers=as_user(KIRAN)).status_code == 404
    assert client.post(f"/api/connections/{row['id']}/withdraw", headers=as_user(DIVYA)).status_code == 404
    assert client.delete(f"/api/connections/{row['id']}", headers=as_user(KIRAN)).status_code == 404
    assert client.post(f"/api/connections/{row['id']}/withdraw", headers=as_user(ARJUN)).json()["status"] == "withdrawn"


def test_declined_request_has_a_seven_day_cooldown(client):
    row = send(client).json()
    declined = client.post(f"/api/connections/{row['id']}/respond", json={"accept": False},
                           headers=as_user(DIVYA))
    assert declined.status_code == 200
    assert send(client).status_code == 409
    with psycopg.connect(TEST_URL) as conn:
        conn.execute("UPDATE connections SET responded_at = now() - interval '8 days' WHERE id = %s",
                     (row["id"],))
    assert send(client).status_code == 201


def test_connection_requests_share_the_invitation_daily_limit(client):
    invitation = client.post(
        "/api/invitations", headers=as_user(ARJUN),
        json={"kind": "invite", "team_id": TEAM, "receiver_id": VIKRAM, "message": "Join our team?"},
    )
    assert invitation.status_code == 201
    assert send(client, ARJUN, DIVYA).status_code == 201
    assert send(client, ARJUN, NISHA).status_code == 201
    assert send(client, ARJUN, FARHAN).status_code == 429

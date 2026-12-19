"""API tests against a real PostgreSQL database with the sample data (see conftest.py)."""
import pytest

ARJUN, PRIYA, MEERA, KIRAN = (f"00000000-0000-0000-0000-{n:012d}" for n in (1, 2, 3, 4))
RAHUL, DIVYA, SANJAY, ANITA = (f"00000000-0000-0000-0000-{n:012d}" for n in (5, 6, 7, 8))
VIKRAM, NISHA, FARHAN, LAKSHMI = (f"00000000-0000-0000-0000-{n:012d}" for n in (9, 10, 11, 12))
RAVI_HIDDEN, SNEHA, IMRAN, POOJA_EVENT_ONLY = (f"00000000-0000-0000-0000-{n:012d}" for n in (13, 14, 15, 16))
TEAM = "10000000-0000-0000-0000-000000000001"
PHONE_KIRAN = "+91 90000 00004"


def as_user(uid):
    return {"X-User-Id": uid}


def role_id(client, name):
    return next(r["id"] for r in client.get("/api/catalog/roles").json() if r["name"] == name)


def skill_id(client, name):
    return next(s["id"] for s in client.get("/api/catalog/skills").json() if s["name"] == name)


def event_id(client):
    return client.get("/api/events").json()[0]["id"]


def run_match(client, uid, roles, **extra):
    body = {"event_id": event_id(client), "team_id": TEAM,
            "needed_role_ids": [role_id(client, r) for r in roles], **extra}
    return client.post("/api/matching/run", json=body, headers=as_user(uid))


# ------------------------------------------------------------------ basics
def test_health_and_catalog(client):
    assert client.get("/health").json()["status"] == "ok"
    assert len(client.get("/api/catalog/roles").json()) == 6
    levels = client.get("/api/catalog/levels").json()
    assert [l["level"] for l in levels] == ["beginner", "intermediate", "advanced"]
    events = client.get("/api/events").json()
    assert len(events) == 3 and all(e["sample_data_label"] for e in events)


def test_weights_endpoint_adds_up(client):
    data = client.get("/api/matching/weights").json()
    for preset in data["presets"].values():
        assert sum(preset.values()) == pytest.approx(1.0, abs=1e-3)


def test_login_required(client):
    assert client.get("/api/students/me").status_code == 401
    assert client.get("/api/students/me", headers=as_user("00000000-0000-0000-0000-0000000000aa")).status_code == 404


# ------------------------------------------------------------------ matching
def test_matching_for_team_with_gaps(client):
    r = run_match(client, ARJUN, ["Presenter", "Backend"])
    assert r.status_code == 200, r.text
    data = r.json()
    ids = [x["student_id"] for x in data["results"]]
    assert RAVI_HIDDEN not in ids                      # hidden profile never appears
    assert PRIYA not in ids and MEERA not in ids       # teammates are not recommended
    assert ARJUN not in ids
    assert KIRAN not in ids                            # weekdays only: fails the availability filter
    assert data["results"], "expected some candidates"
    for item in data["results"]:
        total = sum(c["contribution"] for c in item["breakdown"].values())
        assert item["match_score"] == pytest.approx(total * 100, abs=0.1)
        assert item["reasons"], "every recommendation needs a reason"
        assert item["sample_data_label"]
        assert item["verified"] is True
    assert sum(data["weights"].values()) == pytest.approx(1.0, abs=1e-3)
    backend = data["grouped_by_role"]["Backend"]
    assert backend and backend[0] in (DIVYA, IMRAN)    # the strongest backend candidates lead
    assert data["grouped_by_role"]["Presenter"][0] == VIKRAM
    assert data["disclaimer"]


def test_second_ml_student_adds_little_when_team_has_ml(client):
    """Arjun's team already has strong ML, so a second ML student fills no gap; a backend developer does."""
    r = run_match(client, ARJUN, ["ML/AI", "Backend"], limit=30)
    by_id = {x["student_id"]: x for x in r.json()["results"]}
    assert by_id[RAHUL]["breakdown"]["gap"]["score"] == 0.0
    assert by_id[DIVYA]["breakdown"]["gap"]["score"] > 0.9
    assert by_id[DIVYA]["match_score"] > by_id[RAHUL]["match_score"]
    assert any("already covers" in c for c in by_id[RAHUL]["cautions"])


def test_priority_changes_weights(client):
    data = run_match(client, ARJUN, ["Backend"], priority="skill_gaps_first").json()
    assert data["weights"]["gap"] == pytest.approx(0.35, abs=1e-3)
    data = run_match(client, ARJUN, ["Backend"], priority="weekend_availability").json()
    assert data["weights"]["availability"] == pytest.approx(0.30, abs=1e-3)
    assert data["searcher_availability"]["weekends"] is True


def test_matching_requires_team_membership(client):
    r = run_match(client, KIRAN, ["Backend"])
    assert r.status_code == 403


def test_not_found_gives_full_reasoning(client):
    assert client.post("/api/safety/block", json={"student_id": VIKRAM}, headers=as_user(ARJUN)).status_code == 201
    data = run_match(client, ARJUN, ["Presenter"]).json()
    assert data["results"] == []
    nf = data["not_found"]
    assert nf["searched"]["roles"] == ["Presenter"]
    assert nf["reasons"] and nf["next_steps"]
    relax = next(a for a in nf["alternatives"] if a["idea"].startswith("Relax"))
    assert relax["examples"][0]["name"] == "Kiran Raj"          # free on weekdays instead
    text = str(nf)
    assert "Vikram" not in text                                  # blocked student is never revealed
    assert "Ravi" not in text                                    # neither is the hidden profile


def test_blocked_student_disappears_from_results(client):
    before = [x["student_id"] for x in run_match(client, ARJUN, ["Presenter", "Backend"]).json()["results"]]
    assert VIKRAM in before
    client.post("/api/safety/block", json={"student_id": VIKRAM}, headers=as_user(ARJUN))
    after = [x["student_id"] for x in run_match(client, ARJUN, ["Presenter", "Backend"]).json()["results"]]
    assert VIKRAM not in after


# ------------------------------------------------------------------ skill percentages
def test_skill_match_hand_calculation(client):
    body = {"student_ids": [ARJUN, PRIYA],
            "skill_ids": [skill_id(client, n) for n in ("Python", "React", "UI Design", "Public Speaking")]}
    data = client.post("/api/matching/skill-match", json=body, headers=as_user(ARJUN)).json()
    pct = {s["name"]: s["skill_percent"] for s in data["per_student"]}
    assert pct["Arjun Kumar"] == 35.0      # Python 1.0 + Public Speaking 0.4 = 1.4 / 4
    assert pct["Priya Sharma"] == 35.0     # React 1.0 + UI Design 0.4 = 1.4 / 4
    g = data["group"]
    assert g["team_coverage_percent"] == 70.0    # 1.0 + 1.0 + 0.4 + 0.4 = 2.8 / 4
    assert set(g["weak_skills"]) == {"UI Design", "Public Speaking"}
    assert "calculation" in data["per_student"][0]


def test_skill_match_cannot_see_hidden_profiles(client):
    body = {"student_ids": [RAVI_HIDDEN], "skill_ids": [skill_id(client, "React")]}
    assert client.post("/api/matching/skill-match", json=body, headers=as_user(ARJUN)).status_code == 404


# ------------------------------------------------------------------ privacy
def test_hidden_profile_and_contact_privacy(client):
    assert client.get(f"/api/students/{RAVI_HIDDEN}", headers=as_user(ARJUN)).status_code == 404
    other = client.get(f"/api/students/{KIRAN}", headers=as_user(ARJUN))
    assert other.status_code == 200
    assert other.json()["contact"] is None
    assert PHONE_KIRAN not in other.text and "kiran@" not in other.text
    teammate = client.get(f"/api/students/{MEERA}", headers=as_user(ARJUN)).json()
    assert teammate["contact"]["email"] == "meera@sample-c.ac.in"


def test_browse_excludes_hidden_and_event_only(client):
    ids = {s["id"] for s in client.get("/api/students?limit=50", headers=as_user(ARJUN)).json()["results"]}
    assert RAVI_HIDDEN not in ids and POOJA_EVENT_ONLY not in ids and ARJUN not in ids
    assert KIRAN in ids
    frontend = role_id(client, "Frontend")
    only = client.get(f"/api/students?role_id={frontend}&limit=50", headers=as_user(ARJUN)).json()["results"]
    assert {s["id"] for s in only} >= {PRIYA, SANJAY}


# ------------------------------------------------------------------ profile creation
def test_profile_creation_with_college_email(client):
    new_id = "11111111-1111-1111-1111-111111111111"
    body = {"name": "New Student", "college": "Test College", "weekends": True, "hours_per_week": 6,
            "skills": [{"skill_id": skill_id(client, "React"), "level": "intermediate",
                        "proof_link": "https://github.com/test-user/demo"}],
            "preferred_role_ids": [role_id(client, "Frontend")], "interests": ["Healthcare", "AI"]}
    ok = client.post("/api/students/me", json=body, headers={**as_user(new_id), "X-User-Email": "new@college.ac.in"})
    assert ok.status_code == 201, ok.text
    prof = ok.json()
    assert prof["verified"] is True and prof["interests"] == ["healthcare", "ai"]
    assert 0 < prof["completeness"]["percent"] < 100 and prof["completeness"]["missing"]
    dup = client.post("/api/students/me", json=body, headers={**as_user(new_id), "X-User-Email": "new@college.ac.in"})
    assert dup.status_code == 409
    assert client.get("/api/students/me", headers=as_user(new_id)).json()["name"] == "New Student"


def test_any_email_signup_is_verified_and_visible(client):
    body = {"name": "Gmail Student", "college": "Personal", "weekends": True, "hours_per_week": 5,
            "skills": [{"skill_id": skill_id(client, "Public Speaking"), "level": "intermediate"}],
            "preferred_role_ids": [role_id(client, "Presenter")]}
    accepted_id = "33333333-3333-3333-3333-333333333333"
    invalid = client.post(
        "/api/students/me", json=body,
        headers={**as_user(accepted_id), "X-User-Email": "not-an-email"},
    )
    assert invalid.status_code == 422
    assert invalid.json()["detail"] == "Please enter a valid e-mail address"

    accepted = client.post(
        "/api/students/me", json=body,
        headers={**as_user(accepted_id), "X-User-Email": "gmail.student@gmail.com"},
    )
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["verified"] is True

    search = client.get("/api/students?q=Gmail%20Student", headers=as_user(ARJUN))
    assert accepted.json()["id"] in {student["id"] for student in search.json()["results"]}

    matching = run_match(client, ARJUN, ["Presenter"], limit=30)
    assert matching.status_code == 200, matching.text
    assert accepted.json()["id"] in {student["student_id"] for student in matching.json()["results"]}

    college = client.post(
        "/api/students/me", json={**body, "name": "College Student"},
        headers={**as_user("55555555-5555-5555-5555-555555555555"),
                 "X-User-Email": "college.student@college.ac.in"},
    )
    assert college.status_code == 201, college.text
    assert college.json()["verified"] is True


def test_profile_validation(client):
    new_id = "22222222-2222-2222-2222-222222222222"
    react = skill_id(client, "React")
    body = {"name": "X", "college": "Y", "skills": [{"skill_id": react, "level": "advanced"},
                                                    {"skill_id": react, "level": "beginner"}]}
    r = client.post("/api/students/me", json=body, headers={**as_user(new_id), "X-User-Email": "x@college.ac.in"})
    assert r.status_code == 422
    bad_link = {"name": "X", "college": "Y", "skills": [{"skill_id": react, "level": "advanced", "proof_link": "javascript:alert(1)"}]}
    r = client.post("/api/students/me", json=bad_link, headers={**as_user(new_id), "X-User-Email": "x@college.ac.in"})
    assert r.status_code == 422


# ------------------------------------------------------------------ invitations and teams
def invite(client, sender, receiver, msg="Join our team?", **extra):
    return client.post("/api/invitations", headers=as_user(sender),
                       json={"kind": "invite", "team_id": TEAM, "receiver_id": receiver, "message": msg, **extra})


def test_invite_accept_flow_and_team_updates(client):
    presenter = role_id(client, "Presenter")
    r = invite(client, ARJUN, VIKRAM, role_id=presenter)
    assert r.status_code == 201, r.text
    inv_id = r.json()["id"]

    inbox = client.get("/api/invitations?box=inbox", headers=as_user(VIKRAM)).json()
    assert inbox[0]["id"] == inv_id and inbox[0]["team_name"].startswith("Team Neural Nest")
    notes = client.get("/api/notifications", headers=as_user(VIKRAM)).json()
    assert notes["unread_count"] == 1 and notes["notifications"][0]["type"] == "invitation_received"

    assert client.post(f"/api/invitations/{inv_id}/respond", json={"accept": True}, headers=as_user(ARJUN)).status_code == 404
    done = client.post(f"/api/invitations/{inv_id}/respond", json={"accept": True}, headers=as_user(VIKRAM))
    assert done.status_code == 200 and done.json()["status"] == "accepted"

    detail = client.get(f"/api/teams/{TEAM}", headers=as_user(ARJUN)).json()
    assert detail["team"]["slots_filled"] == 4
    assert "Presenter" not in detail["skill_gap"]["missing_roles"]       # that role is now filled
    assert "Backend" in detail["skill_gap"]["missing_roles"]
    connected = client.get(f"/api/students/{VIKRAM}", headers=as_user(ARJUN)).json()
    assert connected["contact"]["email"] == "vikram@sample-a.ac.in"
    # a second answer to the same invitation is refused
    assert client.post(f"/api/invitations/{inv_id}/respond", json={"accept": True}, headers=as_user(VIKRAM)).status_code == 409


def test_team_becomes_full_and_refuses_more(client):
    for who in (VIKRAM, DIVYA):
        inv = invite(client, ARJUN, who).json()
        assert client.post(f"/api/invitations/{inv['id']}/respond", json={"accept": True}, headers=as_user(who)).status_code == 200
    team = client.get(f"/api/teams/{TEAM}", headers=as_user(ARJUN)).json()["team"]
    assert team["status"] == "full" and team["slots_open"] == 0
    assert invite(client, ARJUN, IMRAN).status_code == 409                  # no room
    assert client.post(f"/api/teams/{TEAM}/open-slot", headers=as_user(ARJUN)).json()["team"]["status"] == "open"
    assert invite(client, ARJUN, IMRAN).status_code == 201


def test_join_request_flow(client):
    r = client.post("/api/invitations", headers=as_user(DIVYA),
                    json={"kind": "join_request", "team_id": TEAM, "message": "I can build your backend."})
    assert r.status_code == 201, r.text
    inv_id = r.json()["id"]
    assert r.json()["receiver_id"] == ARJUN                                  # goes to the team lead
    assert client.post(f"/api/invitations/{inv_id}/respond", json={"accept": True}, headers=as_user(ARJUN)).status_code == 200
    members = {m["student_id"] for m in client.get(f"/api/teams/{TEAM}", headers=as_user(ARJUN)).json()["members"]}
    assert DIVYA in members


def test_decline_and_withdraw(client):
    inv = invite(client, ARJUN, VIKRAM).json()
    assert client.post(f"/api/invitations/{inv['id']}/respond", json={"accept": False}, headers=as_user(VIKRAM)).json()["status"] == "declined"
    notes = client.get("/api/notifications", headers=as_user(ARJUN)).json()["notifications"]
    assert notes[0]["type"] == "invitation_declined"
    inv2 = invite(client, ARJUN, DIVYA).json()
    assert client.post(f"/api/invitations/{inv2['id']}/withdraw", headers=as_user(ARJUN)).json()["status"] == "withdrawn"


def test_invitation_rules(client):
    assert invite(client, PRIYA, VIKRAM).status_code == 403                  # only the lead invites
    assert invite(client, ARJUN, VIKRAM).status_code == 201
    assert invite(client, ARJUN, VIKRAM).status_code == 409                  # duplicate pending
    assert invite(client, ARJUN, RAVI_HIDDEN).status_code == 404             # hidden profile
    assert invite(client, ARJUN, MEERA).status_code == 409                   # already in the team
    assert client.post("/api/invitations", headers=as_user(ARJUN),
                       json={"kind": "invite", "team_id": TEAM, "receiver_id": DIVYA, "message": "   "}).status_code == 422


def test_daily_invitation_limit(client):
    assert invite(client, ARJUN, VIKRAM).status_code == 201
    assert invite(client, ARJUN, DIVYA).status_code == 201
    assert invite(client, ARJUN, IMRAN).status_code == 201
    r = invite(client, ARJUN, FARHAN)                                         # limit is 3 in the tests
    assert r.status_code == 429 and "Daily limit" in r.json()["detail"]


def test_blocking_stops_invitations(client):
    client.post("/api/safety/block", json={"student_id": VIKRAM}, headers=as_user(ARJUN))
    assert invite(client, ARJUN, VIKRAM).status_code == 404
    assert client.get(f"/api/students/{VIKRAM}", headers=as_user(ARJUN)).status_code == 404
    assert client.get("/api/safety/blocks", headers=as_user(ARJUN)).json()[0]["name"] == "Vikram Singh"
    assert client.post("/api/safety/block", json={"student_id": ARJUN}, headers=as_user(ARJUN)).status_code == 422


def test_report(client):
    ok = client.post("/api/safety/report", headers=as_user(ARJUN),
                     json={"student_id": KIRAN, "reason": "spam", "details": "test"})
    assert ok.status_code == 201
    assert client.post("/api/safety/report", headers=as_user(ARJUN),
                       json={"student_id": KIRAN, "reason": "not-a-reason"}).status_code == 422


def test_notification_settings_are_respected(client):
    client.put("/api/notifications/settings", json={"invites": False, "team_updates": True, "deadlines": True},
               headers=as_user(VIKRAM))
    invite(client, ARJUN, VIKRAM)
    assert client.get("/api/notifications", headers=as_user(VIKRAM)).json()["unread_count"] == 0
    client.put("/api/notifications/settings", json={"invites": True, "team_updates": True, "deadlines": True},
               headers=as_user(DIVYA))
    invite(client, ARJUN, DIVYA)
    note = client.get("/api/notifications?unread_only=true", headers=as_user(DIVYA)).json()
    assert note["unread_count"] == 1
    assert client.post("/api/notifications/read-all", headers=as_user(DIVYA)).json()["marked_read"] == 1


def test_team_privacy_and_gaps(client):
    assert client.get(f"/api/teams/{TEAM}", headers=as_user(KIRAN)).status_code == 404   # non-members learn nothing
    gaps = client.get(f"/api/teams/{TEAM}/gaps", headers=as_user(PRIYA)).json()
    assert set(gaps["missing_roles"]) == {"Backend", "Presenter"}
    assert gaps["summary"].startswith("Missing:")
    assert gaps["slots"] == {"filled": 3, "max": 5, "open": 2}


def test_create_team_one_per_event(client):
    ev = event_id(client)
    r = client.post("/api/teams", headers=as_user(DIVYA),
                    json={"event_id": ev, "name": "Backend Brigade", "max_size": 4,
                          "needed_role_ids": [role_id(client, "Frontend")]})
    assert r.status_code == 201, r.text
    assert r.json()["members"][0]["is_lead"] is True
    again = client.post("/api/teams", headers=as_user(DIVYA), json={"event_id": ev, "name": "Another", "max_size": 4})
    assert again.status_code == 409
    mine = client.get("/api/teams/mine", headers=as_user(DIVYA)).json()
    assert len(mine) == 1 and mine[0]["team"]["name"] == "Backend Brigade"


def test_leave_team_reopens_slot_and_transfers_lead(client):
    left = client.post(f"/api/teams/{TEAM}/leave", headers=as_user(ARJUN)).json()
    assert left == {"left": True, "team_deleted": False}
    detail = client.get(f"/api/teams/{TEAM}", headers=as_user(PRIYA)).json()
    assert detail["team"]["slots_filled"] == 2
    assert sum(1 for m in detail["members"] if m["is_lead"]) == 1
    assert client.get("/api/notifications", headers=as_user(PRIYA)).json()["notifications"][0]["type"] == "member_left"


def test_workspace_tasks_and_links(client):
    h = as_user(PRIYA)
    task = client.post(f"/api/teams/{TEAM}/tasks", json={"title": "Write the README", "owner_id": MEERA}, headers=h)
    assert task.status_code == 201
    tid = task.json()["id"]
    upd = client.patch(f"/api/teams/{TEAM}/tasks/{tid}", json={"status": "done"}, headers=h).json()
    assert upd["status"] == "done" and upd["owner_id"] == MEERA
    assert client.post(f"/api/teams/{TEAM}/tasks", json={"title": "x", "owner_id": KIRAN}, headers=h).status_code == 404
    assert client.post(f"/api/teams/{TEAM}/links", json={"label": "GitHub", "url": "github.com/x"}, headers=h).status_code == 422
    link = client.post(f"/api/teams/{TEAM}/links", json={"label": "GitHub", "url": "https://github.com/x/y"}, headers=h)
    assert link.status_code == 201
    assert client.delete(f"/api/teams/{TEAM}/tasks/{tid}", headers=h).status_code == 204
    assert client.get(f"/api/teams/{TEAM}", headers=as_user(KIRAN)).status_code == 404

# ACE TeamUp Backend (FastAPI + PostgreSQL)

Backend and database for **ACE TeamUp**, the proposed AI Team Finder and Collaboration feature for
AllCollegeEvent.com. This is an **independent prototype**: it does not use any ACE API, database or login.
All demo students and events are fictional and labelled **"Sample data for demonstration"**.

## What is included

| Part | Where |
|---|---|
| PostgreSQL schema (connections, chat, team workspace, constraints, indexes, row level security) | `db/schema.sql` |
| Sample data: 6 roles, 23 skills, 3 events, 16 students, 1 team, sample checklist and notes | `db/seed.sql` |
| Scoring engine (pure Python, no AI model, fully explainable) | `app/services/scoring.py` |
| Matching pipeline (filters, ranking, not-found reasoning) | `app/services/matching.py` |
| REST API (connections, chats, team workspace and existing routers) | `app/routers/` |
| Tests: focused API and agent suites (PostgreSQL required for API coverage) | `tests/` |

The AI agent lives in `app/agent/` (see its README). Not included: e-mail sending, ACE integration.

## 1. Run it locally

You need Python 3.11+ and PostgreSQL 14+ (or Docker).

```bash
# 1. dependencies
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. database (option A: Docker)
docker compose up -d               # creates the database and loads the sample data
#    database (option B: your own PostgreSQL or Supabase)
#    create an empty database, put its connection string in .env, then:
python scripts/init_db.py          # add --reset to wipe and rebuild (destructive)

# 3. settings
cp .env.example .env               # Windows: copy .env.example .env  - then edit it

# 4. start the API
uvicorn app.main:app --reload
```

Open http://localhost:8000/docs for the interactive API documentation.

For an existing database, apply `db/migrations/001_connections_chat_workspace.sql` before starting the updated API.

## 2. Try it (dev mode)

With `AUTH_MODE=dev` you act as a seed student by sending the `X-User-Id` header. Arjun, the lead of
the sample team, is `00000000-0000-0000-0000-000000000001`.

```bash
curl -X POST http://localhost:8000/api/matching/run \
  -H "X-User-Id: 00000000-0000-0000-0000-000000000001" -H "Content-Type: application/json" \
  -d '{"event_id":1,"team_id":"10000000-0000-0000-0000-000000000001","needed_role_ids":[3,5]}'
```

Role ids: 1 ML/AI, 2 Frontend, 3 Backend, 4 UI/UX, 5 Presenter, 6 Researcher (see `GET /api/catalog/roles`).

**Dev mode trusts the header, so use it only on your own machine. Never deploy it publicly.**

## 3. Authentication with Supabase

1. In `.env` set `AUTH_MODE=supabase` and `SUPABASE_JWT_SECRET` (Supabase dashboard, project settings, API).
2. The frontend signs students up with Supabase Auth and sends `Authorization: Bearer <access token>`.
3. After sign-up the frontend calls `POST /api/students/me` to create the profile. Any syntactically
   valid e-mail address is accepted; sign-up does not enforce a college e-mail suffix. New profiles
   are stored with `email_verified=true`, so the **Verified** badge does not prove that an e-mail is
   from a college.

Check this against your project: this code verifies tokens signed with the shared JWT secret (HS256).
Newer Supabase projects can use asymmetric signing keys; if yours does, change `get_identity()` in
`app/auth.py` to verify against your project's public keys. Also keep e-mail confirmation switched on in Supabase,
otherwise anyone can claim any e-mail address.

**Connection string:** use the database connection string with the `postgres` (table owner) role. The schema turns on
row level security with no policies, so the public Supabase REST API cannot read your tables; the owner role used
by this backend bypasses it. Keep the database password and `.env` out of GitHub.

## 4. Matching and scores

```
Match Score = 0.25 Skill + 0.25 Skill Gap Fill + 0.15 Role + 0.15 Availability + 0.10 Interest + 0.10 Experience
```
All component scores are 0 to 1 and the weights add up to 1 (checked at startup). Weights and skill level values
(beginner 0.4, intermediate 0.7, advanced 1.0) are **proposed design choices**: change them in `.env` and tune them
on sample profiles.

1. **Hard filters:** not me, profile visible, e-mail eligibility (college-verified when required), not blocked,
   not already in a team for the event, shares availability (weekdays or weekends), fits at least one needed role.
2. **Skill Match:** average level value over the event's required skills for the role the candidate would fill.
3. **Skill Gap Fill:** how much of the team's *missing* skill the candidate covers. A second ML student on a team
   that already has ML scores 0 here.
4. **Reasons and cautions** are generated from these numbers only (for example "Beginner level in: Slide Design").
5. **Priority presets** (`balanced`, `skill_gaps_first`, `best_skill_match`, `weekend_availability`) raise one weight and
   scale the others so the total stays 1.
6. If nothing matches, the response contains `not_found`: what was searched, why nothing matched, alternatives
   (for example students free on other days) and next steps. It never reveals hidden or blocked profiles.

The score is a **compatibility guide** built from self-declared data. It cannot measure communication or commitment.

## 5. API overview

| Area | Endpoints |
|---|---|
| Catalog | `GET /api/catalog/roles`, `/skills`, `/levels` |
| Events | `GET /api/events`, `GET /api/events/{id}` |
| Profile | `POST /api/students/me`, `GET`/`PUT /api/students/me`, `GET /api/students` (browse), `GET /api/students/{id}` |
| Matching | `POST /api/matching/run`, `POST /api/matching/skill-match`, `GET /api/matching/weights` |
| Teams | `POST /api/teams`, `GET /api/teams/mine`, `GET /api/teams/{id}`, `/gaps`, `PUT /needed-roles`, `POST /open-slot`, `POST /leave` |
| Workspace | `POST`/`PATCH`/`DELETE /api/teams/{id}/tasks`, `POST`/`DELETE /api/teams/{id}/links` |
| Connections | `POST`/`GET /api/connections`, `POST /{id}/respond`, `POST /{id}/withdraw`, `DELETE /{id}` |
| Chat | `GET /api/chats`, `GET`/`POST /{id}/messages`, `POST /{id}/read`, `DELETE /api/messages/{id}`, `POST /{id}/report` |
| Shared workspace | `/api/teams/{id}/checklists`, `/notes`, and `/activity` |
| Invitations | `POST /api/invitations`, `GET /api/invitations?box=inbox|sent`, `POST /{id}/respond`, `POST /{id}/withdraw` |
| Notifications | `GET /api/notifications`, `POST /read-all`, `POST /{id}/read`, `GET`/`PUT /settings` |
| Safety | `POST /api/safety/block`, `DELETE /block/{id}`, `GET /blocks`, `POST /report` |

Safety rules built in: contacts (phone, e-mail) are hidden until students are connected; hidden profiles never appear
in results or browse; blocked students vanish from each other's results; invitations need a short message, are limited
per day (`MAX_INVITES_PER_DAY`) and expire (`INVITE_EXPIRY_DAYS`); one team per student per event is enforced by the
database; every write action is recorded in `audit_log`.

## 6. AI agent

The authenticated Gemini agent, live PostgreSQL tools, streaming chat endpoint, page navigation and
confirmation-gated write actions are implemented in `app/agent/`. See
[`app/agent/README.md`](app/agent/README.md) for setup, capabilities and safeguards. The API key remains in
the backend environment; it is never sent to the browser.

## 7. Tests

```bash
pytest tests/test_scoring.py                  # no database needed
TEST_DATABASE_URL=postgresql://user:pass@localhost:5432/aceteamup_test pytest    # all tests
```
**Warning:** the database in `TEST_DATABASE_URL` is wiped and rebuilt before each API test. Its name must contain
`test`. Never point it at your real database.

## 8. Known limits (be honest in your presentation)

- Sample data only; real ACE events and users are not connected.
- Skill levels are self-declared; proof links are not verified.
- Event deadline notifications are not generated automatically yet (needs a scheduled job).
- Chat is plain text with polling; there is no file or image storage. Teams can also link to external tools.
- Weights are untested guesses until tuned on real feedback.

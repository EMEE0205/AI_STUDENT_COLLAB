# ACE TeamUp

## Quick start

1. Follow [backend/README.md](./backend/README.md) once to configure PostgreSQL and the backend.
2. Copy `frontend/.env.example` to `frontend/.env` and install frontend dependencies once.
3. From PowerShell, start the configured project from this checkout:

   ```powershell
   .\scripts\run-ace-teamup.ps1
   ```

   The script uses the local frontend source, reuses PostgreSQL on port 5432 or 5433, checks the API, and opens the app.
   To run services manually, start `uvicorn app.main:app --reload` in `backend` and `npm run dev` in `frontend`.

**Warning:** Dev login has no password. Anyone who enters another person's e-mail becomes that person. Use it only
for local demos, and switch to Supabase sign-in for real use.

## Connections, chat, and team workspace

Students can send optional-note connection requests and message one another after acceptance. Every team also has
a private team chat, shared checklists, versioned autosaving notes, and an activity feed. Chat is plain text only:
blocking closes direct chat and disconnecting makes it read-only. SKYE never reads chat messages or shared note
bodies unless you paste text into your own message to SKYE. Run the migration in `backend/db/migrations/` for an
existing database; a fresh database is initialized from `backend/db/schema.sql` and `backend/db/seed.sql`.

## AI assistant

A Gemini-powered assistant (floating **Assistant** button) searches teammates, explains scores and skill gaps, checks
connections, unread chat counts and team checklists, drafts invitations or connection requests, opens pages and can
prepare changes that only run when you press **Confirm**. Message contents and shared note bodies are not available
to SKYE. Add `GEMINI_API_KEY` to
`backend/.env` (see [backend/app/agent/README.md](./backend/app/agent/README.md)). Without a key it runs in basic
rule-based mode. Voice is English only and is speech-to-text, assistant, text-to-speech (not native speech-to-speech).

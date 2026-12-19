# ACE TeamUp QA checklist

## Local startup

- [ ] Configure PostgreSQL and backend environment using `backend/README.md`.
- [ ] For an existing database, apply `backend/db/migrations/001_connections_chat_workspace.sql`.
- [ ] Run `scripts/run-ace-teamup.ps1` from PowerShell, or start the backend and frontend manually.
- [ ] Confirm `GET /health`, `GET /api/catalog/roles`, and the frontend login page respond.
- [ ] Use only fictional sample accounts in development mode.

## Connections and privacy

- [ ] Send a connection request with and without a note; verify the recipient gets a notification.
- [ ] Reject self, hidden, blocked, duplicate, and rate-limited requests; verify the declined-request cooldown.
- [ ] Accept and decline as the addressee; withdraw as the requester; disconnect as either connected party.
- [ ] Confirm email/phone are visible only for accepted connections or current teammates.
- [ ] Confirm profile cards and matching results expose `connection_status`.

## Chat and safety

- [ ] Confirm direct chat is created only after connection acceptance and team chat follows membership.
- [ ] Verify non-members cannot list or access messages; removed members lose team chat access immediately.
- [ ] Verify blocked direct chat is unavailable to both sides and disconnected direct chat is read-only.
- [ ] Verify polling uses the last-message cursor, unread counts update, and background polling slows down.
- [ ] Send plain text, try control characters, hit the message rate limit, report a message, and delete only your own message.
- [ ] Confirm attachments are not accepted and SKYE cannot access message contents.

## Shared team workspace

- [ ] Create, rename, and delete a checklist; verify whole-list deletion is lead-only.
- [ ] Add, assign, edit, complete, reopen, reorder, filter, and delete items; verify progress and attribution.
- [ ] Confirm an assignee receives a notification and non-members cannot access workspace endpoints.
- [ ] Edit a shared note from two sessions; verify stale versions return 409 and require an explicit review/merge.
- [ ] Verify autosave, the “Edited by” label, five-second polling, and lead-only note deletion.
- [ ] Confirm activity identifies the actor and action without exposing workspace data to non-members.

## SKYE and accessibility

- [ ] Verify read tools expose connections, unread counts, and checklists but never chat messages or note bodies.
- [ ] Verify connection and checklist write tools show Confirm/Cancel cards and available undo actions.
- [ ] Confirm secrets are redacted from visible and spoken answers.
- [ ] Test navigation, tabs, dialogs, forms, and message actions by keyboard; check labels and visible focus.
- [ ] Enable reduced motion and verify decorative character animations stop.

## Automated checks

- [ ] Backend: `pytest` with `TEST_DATABASE_URL` pointed only at a disposable database whose name contains `test`.
- [ ] Frontend: `npm test` and `npm run build`.

The backend API fixture drops and recreates the `public` schema before each API test. Never use a demo or production database.

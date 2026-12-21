# ACE TeamUp AI Agent

Core principle: **the LLM thinks and talks; code does the numbers, the search and the app actions.**

```
student ──(typed or spoken text)──▶ POST /api/agent/chat/stream
                                       │  login identity (never chosen by the model)
                                       ▼
                         orchestrator ─▶ loop (max 5 model steps) ─▶ tools (parallel, live DB queries)
                                       │            │                    │ call the app's own services/routes
                                       │            ▼                    ▼ with the student's permissions
                                       │       Gemini (key on the server only)
                                       ▼
        RESULT + REASONING (model)  ·  DATA USED + CAVEAT (code)  ·  number check  ·  short spoken summary
```

No Gemini key, quota used up, or a timeout: the same tools run in **basic (rule-based) mode** and the answer says so.
Typed chat supports Tamil, English and Tanglish. Browser voice input remains English-only.

## Setup
1. `pip install -r requirements.txt` (adds `google-genai`).
2. Put `GEMINI_API_KEY=...` (and optionally `GEMINI_MODEL`) in `backend/.env`. Get a key at https://aistudio.google.com/apikey .
   The key lives only in the backend. The browser never sees it.
3. `python scripts/check_gemini.py` shows whether your key and model can answer and call tools.
4. Start the backend and the frontend as usual. The **Assistant** button appears at the bottom right.

## Your requirements, and where each one lives
| Requirement | Where |
|---|---|
| Whole app handled, one tool per feature | `tools/`: navigation, profile, events + catalog, matching, students, teams, invitations, notifications, safety, connections (`list_connections`), chat unread totals (`get_unread_chat_counts`), checklist summaries (`get_team_checklists`), `app_help`, and `writes.py` |
| UI actions: read at once | `open_page` returns a `navigate` action; the frontend opens the page immediately |
| Write actions: Confirm / Cancel + undo | `actions.py`, `security/confirm.py`. The model can only **prepare**. Only `POST /api/agent/actions/{id}/confirm` (the button) executes. 13 actions; 11 have Undo |
| A spoken "yes" never confirms | structural: chat has no way to execute; voice uses the same chat endpoint. Tested (`test_write_is_only_prepared_never_executed_by_chat`) |
| Skill % with reasoning | `skill_percentage` returns the engine's step-by-step calculation; the model only explains it |
| Fast, relevant search | filters first (SQL, then the scoring engine), parallel tools (`tool_registry.execute_many`), streaming events, short cache for static data only |
| Combined requests | AI and rule-based modes handle named event details and teammate matching as separate lookups; matching uses the event id returned by the live event catalog |
| Event details | `get_event` reads stored event dates, themes, team sizes and required skills. The schema has no location field, so SKYE reports locations as unavailable |
| Long questions | The API accepts up to 4,000 characters by default, reports its effective limit in `/status`, and rejects over-limit messages instead of truncating them |
| Data not found: 4 parts | the matching engine's `not_found` is passed as `not_found_four_parts` (searched / why / alternatives / next step); basic mode renders it too |
| Real time | every question runs live queries. Only roles, skills, events and help texts are cached (60 s) |
| Accurate reasons | score breakdown comes from the tool; `calculation_check` recomputes the total; `response_formatter` checks every number in the answer against the tool results, asks the model to fix it once, then writes the answer from the data. We say "traceable to the calculation", never "100% accurate" |
| Only the tools' numbers | same check as above |
| Never invent skills or students | tools only; the instruction says so; unknown ids/names are tool errors |
| Never reveal hidden contacts | contacts are removed from every tool result (`security/sanitize.py`), also from the reply and the spoken summary. Hidden and blocked students are not reachable |
| Never change the ranking | the ranking is the engine's order, passed through unchanged |
| Profile text is data only | people-written text is cleaned, wrapped in `[[user-text]]`, and hidden if it looks like an instruction to an AI |
| Logged-in student's permissions only | tools take `me` from the login; `student_id` is not an argument; execution calls the app's own route functions |
| Max 4 to 5 loop steps | `loop_controller.run_loop`, hard ceiling 5; the last step has no tools |
| Reply format | Result, Reasoning (model) + Data used, Caveat (code) |
| Fallback when the LLM is down | `fallback.py` |
| Audit | `audit_log` entries `agent_chat`, `agent_action_confirmed`, `agent_action_undone` (tool names only, no message text) |

## Voice
* **Option A (built): a chain.** Browser speech-to-text, then the same agent, then a 2 to 3 sentence summary made by code
  (`voice/summary.py`), then browser text-to-speech. **This is not native speech-to-speech.** Recognition is continuous
  across brief pauses and restarts; Done submits accumulated final transcript segments, while cancellation and panel
  closure discard them. Installed browser voices are selectable, with a natural English voice preferred when available;
  slower rate and slightly raised pitch are used for a softer delivery. Stop button, privacy notice before first use,
  typed fallback always available.
  Browser speech recognition works in Chrome and Edge (audio goes to the browser company's service); Firefox has none,
  so typing is used there.
* **Option B (not built): Gemini Live.** Whether it works with a free key is **not verified**. The documents I found
  disagree on free access. Run `python scripts/check_gemini_live.py` with your key: it lists the Live models your key
  can use and tries one session. Build Option B only if that says it works.

## Known limits (honest list)
* The Gemini adapter is tested with the SDK's own types and fake streams, **not with a real key** (no network to Google
  from the build environment). Run `scripts/check_gemini.py` once with your key.
* Confirm/Undo cards are kept in memory: one server process. For several workers, move `security/confirm.py` to a table.
* Prompt-injection protection lowers risk; it cannot make it zero. Writes always need the Confirm button, which limits the damage.
* Chat is available in the app, but message contents are never supplied to SKYE. Shared note bodies are also excluded.
  Students may paste text into their own SKYE message if they explicitly want help with it.
* There is no "browse teams" in the app, so the assistant cannot send join requests (the web app cannot either).
* Accepting or declining an invitation, withdrawing a request and reporting a student cannot be undone by the assistant.
* Browser voice quality and accents depend on the browser.

## Tests
`pytest` (set `TEST_DATABASE_URL`): `tests/agent/` includes end-to-end tests (real database, scripted fake model),
unit tests and adapter tests. Frontend: `npm test` (`src/test/agent.test.jsx`).

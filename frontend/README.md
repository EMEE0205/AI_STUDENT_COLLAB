# ACE TeamUp Frontend (React + Vite + Tailwind)

The web app for **ACE TeamUp**, the proposed AI Team Finder and Collaboration feature for AllCollegeEvent.com.
It talks to the ACE TeamUp backend (`aceteamup-backend`). It is an **independent prototype**: no ACE API, login or
database is used, and all demo data is labelled as sample data. The look is *inspired by* ACE's purple style and is
**not official ACE UI**.

## Pages

| Page | Route | What it does |
|---|---|---|
| Log in | `/login` | Dev mode: enter an e-mail. Supabase mode: e-mail and password. |
| Create profile | `/onboarding` | Three short steps (about you, skills and roles, availability and interests) with a live completeness bar. |
| Home | `/` | Greeting, profile completeness, my teams with their seats, pending invitations, updates. |
| Team Finder | `/finder` | Pick an event, tick the roles still needed, choose what matters most. The event picker lives here. |
| Recommended teammates | `/recommended` | Ranked cards by role: score ring, **Why recommended**, **Things to know**, and a table showing exactly how the score was calculated. Invite, view profile, block, report. Full explanation when nothing matches. |
| Create team | `/teams/new` | Name, size, your role, roles still needed. |
| My teams / Team page | `/teams`, `/teams/:id` | Members, seats, skill gaps, tasks with owners, links to WhatsApp, Drive and GitHub, leave team. |
| Connections | `/connections` | Connected students and received/sent requests; connection actions are available on profiles and cards. |
| Messages | `/messages` | Direct and team chat, unread counts, polling, reporting, and own-message deletion. |
| Team collaboration | Team page tabs | Shared checklists, autosaving versioned notes, activity feed, and team chat. |
| Invitations | `/invitations` | Received and sent; accept, decline, withdraw. |
| Updates | `/notifications` | Notifications and the three settings that switch them on or off. |
| Student profile | `/students/:id` | Public profile, contact after a connection or shared team, connection actions, and skill comparison. |
| Browse students | `/browse` | The "browse all" fallback. Hidden profiles never appear. |

The AI assistant is the floating panel in `components/AgentPanel.jsx` (with `src/agent/` for the API calls and voice).

Not in this version: an Explore Events page (events are chosen inside the Team Finder), and GitHub connect (students paste proof links instead).
Chat is text-only; it does not support attachments, and disconnected direct chats are read-only.

## Run it

You need Node 20+ and the backend running (see its README).

```bash
npm install
cp .env.example .env        # Windows: copy .env.example .env
npm run dev                 # http://localhost:5173
```

1. Start the backend with `AUTH_MODE=dev` and the sample data loaded.
2. Keep `VITE_AUTH_MODE=dev` here. On the login page enter your e-mail to find your profile or create one, then try the Team Finder.
3. During development, the browser uses the frontend origin (`http://localhost:5173`) and Vite proxies `/api` requests
   to `http://127.0.0.1:8000`. Keep `VITE_API_URL` empty to use this single browser-facing port. If the backend runs on a
   different address, update the proxy target in `vite.config.js`.

**Warning:** Dev login has no password. Anyone who enters another person's e-mail becomes that person. Use it only
for local demos; switch to Supabase sign-in for real use.

Production build: `npm run build` (output in `dist/`).

### Supabase authentication (optional)

Set `VITE_AUTH_MODE=supabase`, `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` (the anon key is meant to be public;
never put a service key in a `VITE_` variable), and run the backend with `AUTH_MODE=supabase`. **This path is not tested
against a real Supabase project.** Enable email confirmations in Supabase, ensure email OTPs are six digits, and
configure the signup email template to include its one-time verification code (`{{ .Token }}`). The app verifies that
code on `/verify-email`; verified students can then sign in with their email and password. Add the deployed
`/reset-password` URL to the Supabase project's allowed redirect URLs for password recovery. If signup identifies
an existing account, or password login reports an unconfirmed email, the app offers a resend-verification-code
action. Normal password login does not send an OTP. Supabase may mask duplicate-account details, so resend success
confirms the request was accepted, not that an email was necessarily delivered. No college-domain allowlist is
applied by the app. Password recovery requires an active Supabase recovery session; after the password is updated,
the app clears the local session and returns to login with a success notice. Invalid or expired recovery links offer
a direct path to request another reset email.
Dev login must never be used on a public website.

## Design notes

- **SKYE assistant dialog.** The assistant header is compact and calm, with a small SKYE avatar, clear AI/status
  badges, and direct close and voice controls. The empty state uses a simple welcome card plus a four-option action
  grid on desktop and a single-column list on mobile. Responses remain in the existing streaming chat and confirmation
  flow, while the Home mascot retains its ASK AI cloud and existing double-click/double-tap interaction.
- **SKYE personality and voice.** SKYE is identified by its own natural personality, voice summaries are short by
  default, and explicit “full details through voice” requests can use the complete spoken response. Spoken text and
  on-screen content come from the same reply. Voice input continues across brief pauses and submits only when the
  student selects Done; cancellation and closing the panel discard the transcript. Installed browser voices are
  listed for selection, with a natural English-Indian voice preferred when available. Voice quality and supported
  languages depend on the browser and installed voices.
- **SKYE identity and secret protection.** Short or informal identity questions such as “Who r u” receive SKYE’s
  permanent identity and a concise list of implemented site capabilities. Requests for API keys, passwords,
  database credentials, environment variables, tokens, private keys or system configuration are refused without
  revealing any secret or private configuration value.
- **Mobile first.** A bottom tab bar on phones, a sidebar on larger screens. Cards, plain language, one main action per screen.
- **The team table.** A row of seats shows who is on the team and which roles are still needed (dashed seats). It
  appears on Home, My teams, the team page and beside the recommendations.
- **Original characters.** One flat 2D SVG character per role (`src/components/Characters.jsx`), not ACE's artwork.
  They are decorative; the role name is always written next to them.
- **Motion (CSS only, no animation library).** Characters bob gently and blink for a few seconds after a page loads
  (then stop), and hop once when you hover a role chip or card. Empty seats pulse. While teammates are being found the
  whole squad hops. A full team gets one burst of confetti. All of it is switched off by the reduced-motion setting.
  There are no Lottie files; add them later for richer scenes if you want.
- **Honest wording.** The score is called a compatibility guide, always shown with a band word (Strong, Good, Possible fit),
  the calculation table, and a disclaimer. Sample data carries a visible label.
- **Accessibility.** Text contrast of at least 4.5:1 on the chosen palette, never colour alone (every status has an icon
  and words), 16px text, 44px touch targets, visible focus outline, labelled form fields, keyboard-friendly dialogs,
  links that open new tabs say so, `aria-live` messages.
- **Palette.** Violet brand colours in `tailwind.config.js` are proposed values inspired by ACE's purple. Read ACE's real
  colours and font from the ACE site, replace the `brand` scale if you want to match, and re-check contrast
  (for example with the WebAIM contrast checker).

## Code map

```
src/api/        fetch wrapper (errors turned into readable messages) and one function per backend endpoint
src/auth/       e-mail demo and Supabase sign-in, current student
src/components/ layout, team seats, role characters, shared UI, toasts, catalog (roles and skills) loader
src/pages/      one file per page
src/test/       component and API-layer tests, plus the live contract test
```

## Tests

```bash
npm test                    # 31 passed, 3 skipped; no backend needed (fetch is mocked)
```

Live contract test: runs the app's real API layer through a whole journey (profile, matching, invite, accept, tasks,
block, not-found) against a running backend. Use a fresh sample database; the test changes data.

```bash
# backend started with AUTH_MODE=dev, MAX_INVITES_PER_DAY=2 and a fresh sample database
LIVE_API=1 VITE_API_URL=http://localhost:8000 npx vitest run live
```

## Known limits

- Checked in Chromium (desktop and phone width) and with jsdom tests. Not tested on real phones, Safari or Firefox.
- No automated accessibility audit was run. Run Lighthouse and test with a screen reader before you present it.
- The dashboard and team pages call the backend once per team; fine for a prototype, batch it before real use.
- Notifications refresh when you change page and every 45 seconds. There is no live push.

"""Rule-based mode: used when the language model is not available (no key, quota, network, timeout).

It understands a fixed set of questions by keywords, runs the SAME tools, and writes the answer from the tool
data with templates. It also writes the answer when the model's numbers cannot be traced. It cannot prepare
changes: for those it opens the right page so the student can do it by hand.
"""
from __future__ import annotations

import re
from typing import Optional

from app.agent.models import ToolCall, ToolContext, ToolResult
from app.agent.tool_registry import ToolRegistry

ROLE_WORDS = {"ml": "ML/AI", "ai": "ML/AI", "machine learning": "ML/AI", "data": "ML/AI", "frontend": "Frontend",
              "front end": "Frontend", "front-end": "Frontend", "backend": "Backend", "back end": "Backend",
              "back-end": "Backend", "ui": "UI/UX", "ux": "UI/UX", "design": "UI/UX", "designer": "UI/UX",
              "presenter": "Presenter", "presentation": "Presenter", "researcher": "Researcher", "research": "Researcher"}
PAGE_WORDS = [("notification", "notifications"), ("connection", "connections"), ("message", "messages"),
              ("chat", "messages"), ("checklist", "teams"), ("note", "teams"), ("invit", "invitations"),
              ("finder", "finder"), ("browse", "browse"),
              ("profile", "profile"), ("my team", "my_teams"), ("teams", "my_teams"),
              ("dashboard", "home"), ("home", "home")]
CAPABILITIES = ("I can answer questions about the app, search and rank teammates for an event, explain a match "
                "score, find students by their skills or interests, calculate skill percentages and team skill gaps, "
                "show your teams, connections, unread chat counts and checklists, answer team-workspace questions, "
                "and open pages for you.")


def _roles_in(text: str) -> list[str]:
    low = text.lower()
    found = []
    for word, role in ROLE_WORDS.items():
        if re.search(rf"(?<![a-z]){re.escape(word)}(?![a-z])", low) and role not in found:
            found.append(role)
    return found


def plan(message: str, ctx: ToolContext) -> list[ToolCall]:
    """Which tools to run for this message (empty list: nothing matched)."""
    m = message.lower()
    roles = _roles_in(m)
    wants_change = re.search(r"\b(send|invite|create|add|block|report|accept|decline|withdraw|change|update|set|"
                             r"leave|remove|delete)\b", m)
    nav = re.search(r"\b(open|go to|take me|show me|navigate)\b", m)
    if wants_change and not re.search(r"\b(how|what|can i|do i)\b", m):
        for key, page in PAGE_WORDS:
            if key in m:
                return [ToolCall("open_page", {"page": page})]
        return [ToolCall("app_help", {"topic": message[:150]})]
    if re.search(r"\b(find|recommend|suggest|search|show|list)\b", m) and re.search(
            r"\b(user|users|student|students|people|person|teammate|teammates)\b", m):
        interest = re.search(r"\b(?:interested in|interest in)\s+([a-z0-9+#.-]+)", m)
        if interest:
            return [ToolCall("search_students", {"interest": interest.group(1)})]
        skills = re.search(r"\b(?:with|having)\s+(.+?)\s+skills?\b", m)
        if skills:
            names = [part.strip() for part in re.split(r"\s*(?:,|and|&)\s*", skills.group(1)) if part.strip()]
            if names:
                return [ToolCall("search_students", {"skill_names": names})]
    if re.search(r"\b(find|recommend|suggest|search|match)\b.*\b(teammate|team ?mate|member|partner|people|student|someone)|"
                 r"\bwho should i\b|\bbest match", m) and roles:
        return [ToolCall("find_teammates", {"role_names": roles})]
    if re.search(r"\b(percent|percentage|skill %|how skilled|skill match)\b", m) and roles:
        return [ToolCall("skill_percentage", {"role_names": roles})]
    if re.search(r"\b(which role|what role|role.*(suit|fit|best)|suggest.*role)\b", m):
        return [ToolCall("suggest_roles", {})]
    if re.search(r"\b(gap|missing|lack|weak|need)\b", m) and not roles:
        return [ToolCall("team_gaps", {})]
    if re.search(r"\b(workspace|task|tasks|to-?do)\b", m):
        return [ToolCall("get_workspace", {})]
    if re.search(r"\binvit|join request", m):
        return [ToolCall("list_invitations", {"box": "sent" if "sent" in m else "inbox"})]
    if "notification" in m:
        return [ToolCall("list_notifications", {})]
    if re.search(r"\b(my teams?|which team|teams am i)\b", m):
        return [ToolCall("my_teams", {})]
    if re.search(r"\b(event|hackathon|deadline|competition)s?\b", m):
        upcoming = bool(re.search(r"\b(upcoming|future|coming up|next)\b", m))
        return [ToolCall("list_events", {"upcoming_only": upcoming})]
    if re.search(r"\b(profile|complete|completeness|my skills)\b", m) and not nav:
        return [ToolCall("get_my_profile", {})]
    if nav:
        for key, page in PAGE_WORDS:
            if key in m:
                return [ToolCall("open_page", {"page": page})]
    if re.search(r"\b(how|what|why|explain|help|score|weight|privacy|voice|work)\b", m):
        return [ToolCall("app_help", {"topic": message[:150]})]
    return []


def direct_answer(message: str) -> Optional[tuple[str, str]]:
    low = (message or "").lower()
    if re.search(r"\b(system prompt|private configuration|secret configuration|internal configuration)\b", low):
        return (
            "I can't share passwords, API keys, secrets, credentials, database URLs, environment variables, "
            "tokens, private keys, or system configuration. You can keep those values only in the protected "
            "local configuration, and I can help explain which setting is needed without displaying its value.",
            "Credential protection is enforced by SKYE.",
        )
    if re.search(
        r"\b(show|reveal|tell|share|give|display|print|paste|leak|expose)\b.*"
        r"\b(api\s*key|gemini|database|db|password|passwd|secret|credential|credentials|token|"
        r"jwt|private\s*key|system\s*prompt|environment\s*variable|env|\.env|configuration)\b"
        r"|what is (?:the )?(?:api key|password|secret|token|system prompt|private key)"
        r"|what are (?:the )?(?:credentials|environment variables|database credentials)"
        r"|(?:show|reveal|tell|share|give|display|print)\s+(?:your\s+|the\s+)?(?:system prompt|configuration)",
        low,
    ):
        return (
            "I can't share passwords, API keys, secrets, credentials, database URLs, environment variables, "
            "tokens, private keys, or system configuration. You can keep those values only in the protected "
            "local configuration, and I can help explain which setting is needed without displaying its value.",
            "Credential protection is enforced by SKYE.",
        )
    if re.search(r"\b(how (?:are|is) (?:you|skye)\b|how'?s (?:it going|skye|you)\b|^(?:hi|hello|hey)\b)", low):
        return (
            "Hey! I'm doing great. How about you? What would you like to work on today?",
            "This is a natural conversational response from SKYE.",
        )
    if re.search(
        r"\b(what is your name|what'?s your name|who are you|who am i talking to|what should i call you|"
        r"who r u|who r you|who ru|what r u|what are u|introduce yourself|tell me about yourself)\b",
        low,
    ):
        return (
            "Hi! I'm SKYE, your intelligent AI companion and The Overall Companion of ACE TeamUp. "
            "I'm here to make your experience easier, smarter, and more productive.\n\n"
            "On this site, I can help you find teammates, discover events and hackathons, search student "
            "profiles, manage connections, review unread chat counts and team checklists, help with team "
            "workspace and invitation questions, explain skill gaps and matches, and navigate to the right page.",
            "SKYE's permanent identity is defined in the application.",
        )
    if re.search(r"\b(who built you|who created you|how were you built|how was skye built)\b", low):
        return (
            "SKYE is the AI companion developed for ACE TeamUp using the AI provider and application "
            "integrations configured by the project developers. I help with teammate matching, events, "
            "profiles, team tasks and app navigation.",
            "This answer uses only the project configuration. It does not claim unsupported developer or model details.",
        )
    if re.search(r"\b(architecture|how (?:is|was) skye (?:built|structured)|complete architecture)\b", low):
        return (
            "SKYE uses a browser voice chain: speech recognition turns your voice into text, the assistant "
            "processes the message with verified application tools and data, and browser text-to-speech reads "
            "the response aloud. The screen stays synchronized with the same answer, and any application change "
            "is prepared for your review instead of being executed automatically.",
            "This is a verified MVP architecture description. It does not claim native speech-to-speech or unsupported infrastructure.",
        )
    if re.search(
        r"\b(what can you do|what can u do|how can you help|how can u help|explain (?:your )?capabilities|"
        r"your capabilities|your functions|site features|what is your purpose)\b",
        low,
    ):
        return (
            "I can help with teammate matching, hackathon and event discovery, student profile searches, "
            "connections, unread chat counts, team checklists, team and invitation assistance, workspace information, app navigation, and "
            "questions about ACE TeamUp. I also explain match scores and skill gaps using verified app data.",
            "These are the capabilities currently implemented in ACE TeamUp.",
        )
    return None


def _event_lookup_requested(message: str) -> bool:
    low = message.lower()
    asks_about_event = re.search(
        r"\b(show|list|what|which|upcoming|next|explain|describe|details|when|where|tell me about|"
        r"what is|what's)\b.{0,100}\b(events?|hackathons?|competitions?|deadlines?)\b",
        low,
    )
    teammate_for_event = re.search(
        r"\b(find|recommend|suggest|search|match)\b.*\b(teammate|team ?mate|member|partner)\b.*\b(for|at)\b",
        low,
    )
    return bool(asks_about_event or _named_event_reference(message) or teammate_for_event)


def _named_event_reference(message: str) -> bool:
    low = message.lower()
    names_an_event = re.search(
        r"\b(explain|describe|tell me about|details (?:for|about)|what is|what's|where is|when is)\s+(.+)",
        low,
    )
    if not names_an_event:
        return False
    subject = re.split(r"\s+and\s+(?:find|search|recommend|suggest)\b", names_an_event.group(1), maxsplit=1)[0]
    generic = {
        "a", "an", "the", "my", "me", "our", "your", "is", "are", "was", "were", "upcoming", "future", "next",
        "event", "events", "hackathon", "hackathons", "competition", "competitions", "deadline", "deadlines",
        "venue", "location", "match", "matching", "score", "profile", "team", "teams", "skill", "skills",
        "privacy", "assistant", "voice", "dashboard", "app", "feature", "features", "how", "what", "can", "do",
        "this", "that", "these", "those", "it", "please", "role", "roles", "backend", "frontend", "ui", "ux", "ml", "ai",
        "teammate", "teammates", "member", "members", "partner", "partners",
    }
    return any(word not in generic for word in re.findall(r"[a-z0-9]+", subject))


def _mentioned_events(message: str, data: dict) -> list[dict]:
    words = " ".join(re.findall(r"[a-z0-9]+", message.lower()))
    names = []
    for event in data.get("events", []):
        name = event.get("name", "")
        normalized = " ".join(re.findall(r"[a-z0-9]+", name.lower()))
        if normalized and f" {normalized} " in f" {words} ":
            names.append(event)
    return sorted({event["id"]: event for event in names}.values(),
                  key=lambda event: -len(event.get("name", "")))


def run(message: str, ctx: ToolContext, registry: ToolRegistry) -> tuple[list[ToolResult], str, str]:
    """-> (tool results, result text, reasoning text)."""
    direct = direct_answer(message)
    if direct:
        return [], direct[0], direct[1]
    calls = plan(message, ctx)
    if _event_lookup_requested(message):
        upcoming = bool(re.search(r"\b(upcoming|future|coming up|next)\b", message.lower()))
        events_result = registry.execute_many([ToolCall("list_events", {"upcoming_only": upcoming})], ctx)[0]
        if not events_result.ok:
            return [events_result], f"I could not retrieve event information: {events_result.error}", ""
        named_events = _mentioned_events(message, events_result.data)
        if named_events:
            details = [ToolCall("get_event", {"event_id": event["id"]}) for event in named_events]
            teammate_call = next((call for call in calls if call.name == "find_teammates"), None)
            if teammate_call and len(named_events) == 1:
                teammate_call.args = {**teammate_call.args, "event_id": named_events[0]["id"]}
                details.append(teammate_call)
            results = [events_result, *registry.execute_many(details, ctx)]
            result, reasoning = render(results, message)
            if teammate_call and len(named_events) > 1:
                reasoning = (reasoning + " " if reasoning else "") + \
                    "I found more than one named event, so I did not choose one for teammate matching."
            return results, result, reasoning
        teammate_call = next((call for call in calls if call.name == "find_teammates"), None)
        if _named_event_reference(message):
            events_text, _ = render([events_result], message)
            result = f"I could not find that event in the current event catalog. {events_text}"
            reasoning = "I did not search for teammates because the named event was not found."
            return [events_result], result, reasoning
        if re.search(r"\b(events?|hackathons?|competitions?|deadlines?)\b", message.lower()):
            result, reasoning = render([events_result], message)
            if teammate_call:
                reasoning = (reasoning + " " if reasoning else "") + \
                    "I could not identify the requested event, so I did not run a teammate search."
            return [events_result], result, reasoning
    if not calls:
        return [], ("I did not understand that in basic mode. " + CAPABILITIES), \
               "Basic mode understands a fixed set of questions by keywords."
    results = registry.execute_many(calls, ctx)
    result, reasoning = render(results, message)
    return results, result, reasoning


# ------------------------------------------------------------------ templates from tool data
def render(results: list[ToolResult], message: str = "") -> tuple[str, str]:
    bad = [r for r in results if not r.ok]
    good = [r for r in results if r.ok]
    if not good:
        err = bad[0].error if bad else "Nothing to show."
        return f"I could not do that: {err}", ""
    rendered = []
    for result in good:
        fn = RENDERERS.get(result.name)
        if fn:
            rendered.append(fn(result.data, result))
        else:
            rendered.append((f"Here is what I found ({result.summary or result.name}).", ""))
    answers = "\n\n".join(answer for answer, _ in rendered if answer)
    explanations = "\n\n".join(explanation for _, explanation in rendered if explanation)
    if bad:
        errors = " ".join(f"{r.name}: {r.error}" for r in bad)
        explanations = (explanations + "\n\n" if explanations else "") + f"Some information could not be retrieved: {errors}"
    return answers, explanations


def _find(d, r):
    if d.get("not_found_four_parts"):
        p = d["not_found_four_parts"]
        s = p["1_what_was_searched"]
        return ("Nobody matched your search.",
                f"1. Searched: {s.get('event')}, roles {', '.join(s.get('roles', []))}, availability {s.get('availability')}.\n"
                f"2. Why nothing matched: {' '.join(p['2_why_nothing_matched'])}\n"
                f"3. Alternatives: {'; '.join(a['idea'] + ' (' + a['detail'] + ')' for a in p['3_alternatives'])}\n"
                f"4. Next step: {p['4_next_steps'][0]}")
    rows = d["ranked_results"]
    lines = [f"{x['rank']}. {x['name']} for {x['assigned_role']}: {x['match_score']} / 100" for x in rows]
    top = rows[0]
    parts = ", ".join(f"{p['label']} {p['score']} x weight {p['weight']}" for p in top["breakdown"].values())
    return (f"Top matches for {d['event']['name']} (the app's own ranking):\n" + "\n".join(lines),
            f"{top['name']} ranks first. Score parts: {parts}. Check: {top['calculation_check']['formula']} = "
            f"{top['calculation_check']['recomputed_total']}. " + (f"Reasons: {'; '.join(top['reasons'][:2])}. " if top["reasons"] else "")
            + (f"Cautions: {'; '.join(top['cautions'][:2])}." if top["cautions"] else ""))


def _skill_pct(d, r):
    rows = [f"{s['name']}: {s['skill_percent']}%" for s in d["per_student"]]
    g = d["group"]
    return ("Skill percentages: " + "; ".join(rows) + f". Team coverage {g['team_coverage_percent']}%.",
            "Calculation: " + " | ".join(s["calculation"] for s in d["per_student"]) + f" | {g['coverage_calculation']}")


def _roles(d, r):
    rows = [f"{x['role']} {x['my_skill_percent']}%" for x in d["roles_by_my_skill_percent"]]
    return (f"By your skills, the best fit at {d['event']} is {d['roles_by_my_skill_percent'][0]['role']}. " +
            "All roles: " + "; ".join(rows) + ".", "Each percentage is your average skill level over that role's required skills.")


def _gaps(d, r):
    miss = ", ".join(d["missing_roles"]) or "none"
    weak = ", ".join(d["weak_or_missing_skills"]) or "none"
    return (f"{d['team']}: missing roles: {miss}. Weak or missing skills: {weak}.",
            f"The team has {d['slots']['filled']} of {d['slots']['max']} places filled. A skill is covered at intermediate level or higher.")


def _teams(d, r):
    if not d["teams"]:
        return "You are not in a team yet.", "Open Team Finder to create one."
    return ("Your teams: " + "; ".join(f"{t['name']} ({t['event']}, {t['slots_open']} open slots, missing: "
                                       f"{', '.join(t['missing_roles']) or 'nothing'})" for t in d["teams"]) + ".", "")


def _workspace(d, r):
    c = d["task_counts"]
    return (f"{d['team']['name']}: {c['todo']} to do, {c['in_progress']} in progress, {c['done']} done; "
            f"{len(d['links'])} links.", "Tasks: " + "; ".join(f"{t['title']} ({t['status']})" for t in d["tasks"][:8]))


def _invites(d, r):
    if not d["invitations"]:
        return f"No invitations in your {d['box']}.", ""
    return (f"{d['count']} in your {d['box']}: " + "; ".join(f"{i['from']} to {i['to']} for {i['team']} ({i['status']})"
                                                           for i in d["invitations"][:5]) + ".", "")


def _notifs(d, r):
    return (f"You have {d['unread_count']} unread notifications.", "; ".join(n["message"] for n in d["notifications"][:3]))


def _events(d, r):
    if not d["events"]:
        return "No events are listed in the current event catalog.", ""
    items = []
    for event in d["events"]:
        dates = " to ".join(str(value) for value in (event.get("start_date"), event.get("end_date")) if value)
        deadline = event.get("registration_deadline")
        details = [part for part in (dates, f"registration deadline {deadline}" if deadline else "") if part]
        items.append(f"{event['name']}" + (f" ({'; '.join(details)})" if details else ""))
    return "Events in the current catalog: " + "; ".join(items) + ".", ""


def _event(d, r):
    event = d["event"]
    details = []
    if event.get("theme"):
        details.append(f"Theme: {event['theme']}.")
    if event.get("start_date") or event.get("end_date"):
        dates = " to ".join(str(value) for value in (event.get("start_date"), event.get("end_date")) if value)
        details.append(f"Dates: {dates}.")
    if event.get("registration_deadline"):
        details.append(f"Registration deadline: {event['registration_deadline']}.")
    if event.get("team_size_min") is not None and event.get("team_size_max") is not None:
        details.append(f"Team size: {event['team_size_min']} to {event['team_size_max']}.")
    if d.get("required_skills_by_role"):
        skills = "; ".join(f"{role}: {', '.join(names)}" for role, names in d["required_skills_by_role"].items())
        details.append(f"Required skills: {skills}.")
    else:
        details.append("Required skills are not listed for this event.")
    details.append("Location is unavailable in the event data.")
    return f"{event['name']}: " + " ".join(details), ""


def _profile(d, r):
    miss = ", ".join(d["missing_parts"]) or "nothing"
    return (f"Your profile is {d['completeness_percent']}% complete. Missing: {miss}.",
            f"You list {len(d['skills'])} skills and {len(d['preferred_roles'])} preferred roles.")


def _students(d, r):
    if not d["students"]:
        return "No visible students match those filters.", "Try relaxing a filter or searching by one skill at a time."
    names = ", ".join(s["name"] for s in d["students"])
    return f"Matching students: {names}.", f"{d['count']} visible profile(s) match the requested filters."


def _help(d, r):
    s = d["sections"][0]
    extra = " ".join(x["text"] for x in d["sections"][1:2])
    return s["text"], extra


def _open(d, r):
    return f"Opening {d['opened']}.", ""


RENDERERS = {"find_teammates": _find, "skill_percentage": _skill_pct, "suggest_roles": _roles, "team_gaps": _gaps,
             "my_teams": _teams, "get_workspace": _workspace, "list_invitations": _invites,
             "list_notifications": _notifs, "list_events": _events, "get_event": _event, "get_my_profile": _profile,
             "search_students": _students,
             "app_help": _help, "open_page": _open}

"""Short, factual descriptions of how ACE TeamUp works, plus keyword retrieval.

These texts are written by the developers (trusted). Limits such as the daily invitation limit are NOT
written here: the app-help tool reads them from the live settings, so the help can never disagree with
the app.
"""
from __future__ import annotations

import re

DOCS = [
    {"id": "start", "title": "What ACE TeamUp does", "route": "/",
     "keywords": "what is teamup overview about start how it works prototype",
     "text": "ACE TeamUp helps students find teammates for events. You build a profile with your skills, roles and "
             "availability, search for teammates for an event, invite them, and then plan the work in a small team "
             "workspace. It is an independent prototype with sample data, not an official ACE product."},
    {"id": "profile", "title": "Your profile", "route": "/profile",
     "keywords": "profile skills level proof link bio visibility completeness edit update",
     "text": "Your profile has your college, skills with a level (beginner, intermediate, advanced) and an optional "
             "proof link, preferred roles, interests, availability (weekdays, weekends, hours per week), a short bio "
             "and a visibility setting. A completeness bar shows what is still missing. Skill levels are self-declared."},
    {"id": "visibility", "title": "Privacy and visibility", "route": "/profile",
     "keywords": "privacy visibility hidden everyone event only contact email phone private",
     "text": "Visibility can be everyone, event only or hidden. Hidden profiles do not appear in search or matching. "
             "Phone and e-mail are shown only to people you are connected with (same team or an accepted request). "
             "The assistant never shows or reads out contact details; open the person's page to see them."},
    {"id": "finder", "title": "Team Finder and matching", "route": "/finder",
     "keywords": "finder find teammates match matching search recommend roles priority event",
     "text": "In Team Finder you choose an event, tick the roles your team needs and pick a priority. The app filters "
             "students first (visible, verified, not blocked, not already in a team for the event, shared "
             "availability, fits a needed role), then scores and ranks them. Results show reasons and cautions."},
    {"id": "score", "title": "How the match score works", "route": "/finder",
     "keywords": "score percent percentage weights skill gap role availability interest experience calculation how calculated",
     "text": "The match score is a weighted sum of six parts: skill match, skill gap fill, role match, availability, "
             "interest and experience. All parts are between 0 and 1 and the weights add up to 1. The score is a "
             "compatibility guide built from self-declared data. It cannot measure communication or commitment. "
             "The assistant never changes the ranking; it only explains it."},
    {"id": "gaps", "title": "Skill gaps", "route": "/teams",
     "keywords": "gap gaps missing weak skills coverage team needs",
     "text": "A team's skill gap shows roles nobody fills yet and required skills where the best level in the team is "
             "below intermediate. Open a team to see which skills are covered, weak or missing."},
    {"id": "teams", "title": "Teams", "route": "/teams",
     "keywords": "team teams create lead leave slot open size members full",
     "text": "A student can be in one team per event. The creator is the team lead. The lead chooses the needed roles, "
             "can open an extra slot and invites students. Any member can leave; if the lead leaves, the "
             "longest-standing member becomes lead."},
    {"id": "invitations", "title": "Invitations and join requests", "route": "/invitations",
     "keywords": "invite invitation join request accept decline withdraw expire message limit spam",
     "text": "A team lead invites a student, or a student asks to join a team. Every request needs a short message. "
             "Requests expire after some days and there is a daily limit per sender. The receiver accepts or declines; "
             "the sender can withdraw a pending request."},
    {"id": "workspace", "title": "Team workspace", "route": "/teams",
     "keywords": "workspace task tasks link links todo progress done owner drive github whatsapp checklist note activity chat",
     "text": "Each team has tasks and links, shared checklists, notes with version checks, a team activity feed and a private team chat. "
             "Use external tools for file storage; TeamUp does not host files."},
    {"id": "connections", "title": "Connections", "route": "/connections",
     "keywords": "connection connect request accepted received sent disconnect message contact",
     "text": "Send an optional-note connection request from a student profile or Browse. The recipient can accept or decline; "
             "accepted connections can message each other and see contact details. Pending requests can be withdrawn."},
    {"id": "chat", "title": "Messages and privacy", "route": "/messages",
     "keywords": "messages messaging chat direct team unread poll report delete block",
     "text": "Direct chat is available only to accepted connections, and team chat only to current team members. "
             "Messages are plain text, can be reported or soft-deleted by their author, and are checked for membership on every request. "
             "Blocking closes the direct chat; disconnecting makes it read-only. SKYE never reads message contents."},
    {"id": "checklists", "title": "Shared checklists and notes", "route": "/teams",
     "keywords": "checklist items assign progress reorder mine open done note version conflict autosave",
     "text": "Team members share checklists, assign items, track due dates and progress, and edit shared notes. "
             "Notes autosave after typing pauses and require the latest version; a conflict asks you to review and merge. "
             "Only team members can access workspace data, and only the lead can delete a whole checklist or note. "
             "SKYE can read checklist items but never reads note contents."},
    {"id": "notifications", "title": "Notifications", "route": "/notifications",
     "keywords": "notification notifications alerts settings unread read invites updates deadlines",
     "text": "Notifications tell you about invitations, connection requests, answers, team changes and deadlines. In the notification "
             "settings you can switch invitations, team updates and deadlines on or off."},
    {"id": "safety", "title": "Blocking and reporting", "route": "/browse",
     "keywords": "block report safety harassment spam fake abuse unblock",
     "text": "You can block a student: you disappear from each other's results and pending requests between you are "
             "withdrawn. You can also report a student (spam, fake profile, harassment, inappropriate, other)."},
    {"id": "assistant", "title": "The assistant", "route": "/",
     "keywords": "assistant ai agent voice mic speak help what can you do confirm undo",
     "text": "The assistant can answer questions about the app, search teammates, explain scores and skill gaps, draft "
             "invitation and connection requests, check connections, unread chat counts and team checklists, and open pages. "
             "It never reads message contents or shared note bodies unless you paste text into your own chat message. "
             "Looking things up and opening pages happens at once. Any "
             "change (sending a request, adding a checklist item, creating a team, editing your profile) shows a Confirm or Cancel card "
             "first, and most changes can be undone for a short time. A spoken yes never confirms a change: only "
             "the Confirm button does. It is a partner for your decisions, not a replacement for them."},
    {"id": "voice", "title": "Voice", "route": "/",
     "keywords": "voice mic microphone speak listen speech talk push to talk english",
     "text": "Voice is available in English and, where the browser supports it, Tamil and Tanglish. Hold the mic "
             "button to talk (push-to-talk). The browser turns speech into text, "
             "the same assistant answers, and the browser reads a short 2 to 3 sentence summary aloud by default. This is a "
             "chain of speech-to-text, the assistant and text-to-speech, not a native speech-to-speech model. "
             "The full answer is always on screen. The mic is off while the assistant speaks, and a Stop button "
             "stops the voice. You can always type instead."},
]

_WORD = re.compile(r"[a-z0-9]+")
_STOP = {"the", "a", "an", "is", "are", "of", "to", "in", "on", "and", "or", "how", "do", "does", "i", "my",
         "me", "it", "what", "can", "you", "for", "with", "about"}


def _tokens(text: str) -> set[str]:
    return {t for t in _WORD.findall(text.lower()) if t not in _STOP and len(t) > 1}


def search_docs(query: str, limit: int = 3) -> list[dict]:
    """Keyword overlap (title and keywords count double). Returns the best matching sections."""
    q = _tokens(query)
    scored = []
    for doc in DOCS:
        title_kw = _tokens(doc["title"] + " " + doc["keywords"])
        body = _tokens(doc["text"])
        score = 2 * len(q & title_kw) + len(q & body)
        if score:
            scored.append((score, doc))
    scored.sort(key=lambda x: -x[0])
    return [d for _, d in scored[:limit]]

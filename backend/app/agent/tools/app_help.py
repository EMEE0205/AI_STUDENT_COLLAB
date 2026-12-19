"""How the app works. Texts are developer-written; the limits are read from the live settings."""
from __future__ import annotations

from app.agent import backend as app
from app.agent.knowledge.app_docs import DOCS, search_docs
from app.agent.models import ToolSpec
from app.agent.tools._common import schema


def app_help(ctx, conn, a):
    topic = a.get("topic", "")
    hits = search_docs(topic, 3) or [d for d in DOCS if d["id"] in ("start", "assistant")]
    s = app.get_settings()
    return {"sections": [{"title": d["title"], "text": d["text"], "page": d["route"]} for d in hits],
            "limits": {"max_invitations_per_day": s.max_invites_per_day, "invitation_expiry_days": s.invite_expiry_days,
                       "team_size_min": 2, "team_size_max": 10},
            "weights": {k: round(v, 2) for k, v in s.base_weights.items()},
            "_summary": f"App help: {', '.join(d['title'] for d in hits)}"}


SPEC = ToolSpec("app_help", "How the app works: profile, matching, score, skill gaps, teams, invitations, workspace, "
                "notifications, privacy, safety, the assistant and voice. Also the live limits and weights.",
                schema({"topic": {"type": "string", "maxLength": 200}}, ["topic"]), app_help,
                label="Looking up app help", cacheable=True)

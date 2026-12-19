"""Tool registry: one module per application feature."""
from __future__ import annotations

from app.agent.actions import ACTIONS, tool_spec_for
from app.agent.tool_registry import ToolRegistry
from app.agent.tools import app_help, connections, events, invitations, matching, navigation, notifications, profile, students, teams, workspace
from app.agent.tools import writes  # noqa: F401  (importing registers every write action)


def build_registry() -> ToolRegistry:
    reg = ToolRegistry()
    for spec in (
        [app_help.SPEC, navigation.SPEC, profile.SPEC]
        + events.SPECS + matching.SPECS + students.SPECS + teams.SPECS
        + invitations.SPECS + notifications.SPECS + connections.SPECS + workspace.SPECS
    ):
        reg.register(spec)
    for defn in ACTIONS.values():
        reg.register(tool_spec_for(defn))
    return reg

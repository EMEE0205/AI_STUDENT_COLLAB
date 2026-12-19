"""Exceptions shared by the agent modules."""


class AgentError(Exception):
    """Base class."""


class LLMUnavailable(AgentError):
    """The language model cannot be used right now (no key, quota, network, timeout)."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


class ToolError(AgentError):
    """A tool failed in a way the model (and the student) can be told about."""

    def __init__(self, message: str, code: str = "tool_error"):
        super().__init__(message)
        self.message = message
        self.code = code


class ActionError(AgentError):
    """A confirm / cancel / undo request cannot be done. `status` is the HTTP status to answer with."""

    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.message = message
        self.status = status

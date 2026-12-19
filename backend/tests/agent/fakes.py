"""A scripted stand-in for the language model, so the agent can be tested without Gemini or a key."""
from app.agent.models import ToolCall


class FakeLLM:
    name = "fake"

    def __init__(self, script, available=True):
        self.script = list(script)
        self.calls = []
        self._available = available

    def available(self):
        return self._available

    def stream_turn(self, messages, tools, system, allow_tools=True):
        self.calls.append({"n_messages": len(messages), "tools": [t["name"] for t in tools], "allow_tools": allow_tools,
                           "system": system})
        step = self.script.pop(0) if self.script else {"text": "RESULT: Done."}
        if callable(step):
            step = step(messages)
        if isinstance(step, Exception):
            raise step
        if step.get("text"):
            yield ("text", step["text"])
        if step.get("calls") and allow_tools:
            yield ("calls", [ToolCall(n, a) for n, a in step["calls"]])
        yield ("done", {"raw": None})


def last_tool_data(messages, index=0):
    tool_msgs = [m for m in messages if m["role"] == "tool"]
    return tool_msgs[-1]["results"][index]["response"]

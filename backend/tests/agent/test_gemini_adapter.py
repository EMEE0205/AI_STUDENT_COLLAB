"""The Gemini adapter, tested WITHOUT network: schemas must be accepted by the SDK, and streamed chunks
(text, thinking, function calls) must be read correctly. A real call with a real key is NOT tested here:
use scripts/check_gemini.py for that."""
import pytest

from app.agent.errors import LLMUnavailable
from app.agent.llm_client import GeminiClient, _classify, collect_turn, to_gemini_schema
from app.agent.models import ToolCall
from app.agent.tools import build_registry

types = pytest.importorskip("google.genai.types")


def test_every_tool_schema_is_accepted_by_the_sdk():
    for decl in build_registry().declarations():
        fd = types.FunctionDeclaration(name=decl["name"], description=decl["description"],
                                       parameters=to_gemini_schema(decl["parameters"]))
        assert fd.name == decl["name"]
    s = to_gemini_schema({"type": "string", "format": "uuid"})
    assert s["type"] == "STRING" and "UUID" in s["description"] and "format" not in s


class _Part:
    def __init__(self, text=None, call=None, thought=False):
        self.text, self.function_call, self.thought = text, call, thought


class _Call:
    def __init__(self, name, args):
        self.name, self.args, self.id = name, args, None


class _Chunk:
    def __init__(self, *parts):
        self.candidates = [type("C", (), {"content": type("K", (), {"parts": list(parts)})()})()]


class _Models:
    def __init__(self, chunks=None, error=None):
        self.chunks, self.error, self.kwargs = chunks, error, None

    def generate_content_stream(self, **kw):
        self.kwargs = kw
        if self.error:
            raise self.error
        return iter(self.chunks)


def _client_with(models):
    c = GeminiClient("key", "gemini-test")
    c._client = type("Cl", (), {"models": models})()
    return c


def test_stream_reads_text_calls_and_skips_thinking():
    models = _Models([_Chunk(_Part("hidden thoughts", thought=True)), _Chunk(_Part("RESULT: hi ")),
                      _Chunk(_Part(call=_Call("find_teammates", {"role_names": ["Backend"], "limit": 3.0})))])
    turn = collect_turn(_client_with(models).stream_turn(
        [{"role": "user", "text": "hello"}], build_registry().declarations(), "system", True))
    assert turn["text"] == "RESULT: hi " and "hidden" not in turn["text"]
    assert turn["calls"][0].name == "find_teammates" and turn["calls"][0].args["role_names"] == ["Backend"]
    assert turn["raw"] is not None
    cfg = models.kwargs["config"]
    assert cfg.automatic_function_calling.disable is True                  # our loop runs the tools, not the SDK
    assert cfg.tools and models.kwargs["model"] == "gemini-test"


def test_tools_are_left_out_on_the_last_step():
    models = _Models([_Chunk(_Part("RESULT: done"))])
    collect_turn(_client_with(models).stream_turn([{"role": "user", "text": "x"}], build_registry().declarations(), "s", False))
    assert not models.kwargs["config"].tools


def test_history_with_tool_results_converts():
    c = GeminiClient("key", "m")
    contents = c._contents([
        {"role": "user", "text": "hi"},
        {"role": "model", "text": "", "calls": [ToolCall("list_events", {})], "raw": None},
        {"role": "tool", "results": [{"name": "list_events", "response": {"ok": True, "count": 3}}]}])
    assert [x.role for x in contents] == ["user", "model", "user"]
    assert contents[2].parts[0].function_response.name == "list_events"


@pytest.mark.parametrize("error,reason", [
    (type("E", (Exception,), {"code": 429})("RESOURCE_EXHAUSTED quota"), "quota"),
    (type("E", (Exception,), {"code": 403})("API key not valid"), "auth"),
    (TimeoutError("timed out"), "timeout"),
    (type("E", (Exception,), {"code": 503})("unavailable"), "server"),
    (RuntimeError("boom"), "error")])
def test_errors_become_short_reasons_without_secrets(error, reason):
    exc = _classify(error)
    assert exc.reason == reason and "key" not in exc.detail.lower() or reason == "auth"


def test_no_key_means_unavailable():
    c = GeminiClient("", "m")
    assert not c.available()
    with pytest.raises(LLMUnavailable):
        list(c.stream_turn([{"role": "user", "text": "x"}], [], "s"))
    with pytest.raises(LLMUnavailable) as e:
        list(_client_with(_Models(error=RuntimeError("secret-key-123 exploded"))).stream_turn(
            [{"role": "user", "text": "x"}], [], "s"))
    assert "secret-key-123" not in e.value.detail

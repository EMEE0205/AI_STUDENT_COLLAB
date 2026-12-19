"""Check that your GEMINI_API_KEY works for what the assistant needs: a normal answer and a tool call.

Run from the backend folder:   python scripts/check_gemini.py
It prints which step worked and, if one failed, the short reason. The key is read from backend/.env and is never printed.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.agent.config import get_agent_settings          # noqa: E402
from app.agent.llm_client import GeminiClient, collect_turn   # noqa: E402
from app.agent.errors import LLMUnavailable               # noqa: E402

TOOL = {"name": "get_time_zone", "description": "Returns the time zone of a city.",
        "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}


def main() -> int:
    s = get_agent_settings()
    if not s.llm_configured:
        print("GEMINI_API_KEY is empty. Put your key in backend/.env (see .env.example).")
        return 1
    client = GeminiClient(s.gemini_api_key, s.gemini_model, s.agent_llm_timeout_s)
    print(f"Model: {s.gemini_model}")
    try:
        turn = collect_turn(client.stream_turn([{"role": "user", "text": "Reply with the single word: ready"}], [], "Be brief.", False))
        print("1. Plain answer :", "OK" if turn["text"].strip() else "empty answer", "->", turn["text"].strip()[:40])
        turn = collect_turn(client.stream_turn([{"role": "user", "text": "What is the time zone of Chennai? Use the tool."}],
                                               [TOOL], "Use tools when useful.", True))
        print("2. Tool calling :", "OK" if turn["calls"] else "the model did not call the tool", "->",
              [(c.name, c.args) for c in turn["calls"]])
    except LLMUnavailable as exc:
        print(f"FAILED: {exc.reason}: {exc.detail}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

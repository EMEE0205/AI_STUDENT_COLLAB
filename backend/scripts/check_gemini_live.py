"""Verify whether Gemini Live (true speech-to-speech) works with YOUR key. Option B of the voice plan is a
stretch goal and has NOT been verified for free keys; this script is how you find out.

Run from the backend folder:   python scripts/check_gemini_live.py
Steps: (1) list the models your key may use with the Live (bidirectional) API, (2) open a Live session with
the first one and exchange one TEXT message. If step 2 works, a speech-to-speech build is possible for your key.
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.agent.config import get_agent_settings   # noqa: E402


async def main() -> int:
    s = get_agent_settings()
    if not s.llm_configured:
        print("GEMINI_API_KEY is empty. Put your key in backend/.env first.")
        return 1
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=s.gemini_api_key)
    live = []
    try:
        for m in client.models.list():
            actions = getattr(m, "supported_actions", None) or []
            if "bidiGenerateContent" in actions:
                live.append(m.name.replace("models/", ""))
    except Exception as exc:         # noqa: BLE001
        print("Could not list models:", type(exc).__name__)
        return 2
    print("Models that support the Live API for this key:", live or "none found")
    if not live:
        return 3
    model = live[0]
    try:
        async with client.aio.live.connect(model=model, config=types.LiveConnectConfig(response_modalities=["TEXT"])) as session:
            await session.send_client_content(turns=types.Content(role="user", parts=[types.Part(text="Say hi in one word.")]),
                                              turn_complete=True)
            async for msg in session.receive():
                if msg.text:
                    print(f"Live session with {model} WORKS. Reply:", msg.text.strip()[:40])
                    return 0
    except Exception as exc:         # noqa: BLE001
        print(f"Live session with {model} FAILED: {type(exc).__name__}: {str(exc)[:160]}")
        print("If this says quota, billing or permission, Live is not available on your current key.")
        return 4
    return 5


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))

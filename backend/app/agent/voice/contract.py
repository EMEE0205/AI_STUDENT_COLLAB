"""What voice is and is not in this build. The reply and /api/agent/status tell the client the truth."""
from __future__ import annotations

from typing import Protocol

VOICE_CAPABILITIES = {
    "option_a": {
        "name": "Chained voice (MVP)",
        "available_in_backend": True,
        "how": "Browser speech-to-text -> the same agent -> a short code-made summary -> browser text-to-speech.",
        "native_speech_to_speech": False,
        "languages": ["English", "English-Indian", "Tamil where supported"],
        "controls": ["push-to-talk", "stop button", "mic off while speaking", "typed fallback", "privacy notice"],
    },
    "option_b": {
        "name": "Gemini Live (true speech-to-speech, stretch goal)",
        "available_in_backend": False,
        "status": "Not built. Whether it works on a free API key has to be verified; run "
                  "scripts/check_gemini_live.py with your key.",
    },
}


class SpeechToText(Protocol):
    def transcribe(self, audio: bytes, language: str = "en") -> str: ...


class TextToSpeech(Protocol):
    def speak(self, text: str, language: str = "en") -> bytes: ...

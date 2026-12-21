"""Agent settings, read from environment variables / the same backend/.env file."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class AgentSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- LLM (Google Gemini through the official google-genai SDK). The key stays on the server only.
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    agent_enabled: bool = True
    agent_llm_timeout_s: float = 25.0

    # --- loop and tools
    agent_max_steps: int = 5            # hard ceiling 5 (the last step never uses tools)
    agent_tool_timeout_s: float = 12.0
    agent_max_tool_calls: int = 12      # per chat request
    agent_max_tool_result_chars: int = 14000
    agent_cache_ttl_s: int = 60         # only for static data (roles, skills, events, app help)

    # --- safety
    agent_rate_limit_per_min: int = 20
    agent_max_message_chars: int = 4000
    agent_history_turns: int = 8
    agent_action_ttl_s: int = 300       # how long a Confirm/Cancel card stays valid
    agent_undo_ttl_s: int = 600         # how long Undo stays available

    # --- voice
    voice_summary_max_sentences: int = 3

    @property
    def steps(self) -> int:
        return max(1, min(5, self.agent_max_steps))

    @property
    def llm_configured(self) -> bool:
        return bool(self.gemini_api_key.strip())


@lru_cache
def get_agent_settings() -> AgentSettings:
    return AgentSettings()

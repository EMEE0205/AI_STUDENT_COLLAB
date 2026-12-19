"""Application settings, read from environment variables / .env file."""
from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://postgres:postgres@localhost:5432/aceteamup"

    auth_mode: str = "dev"  # "dev" or "supabase"
    supabase_jwt_secret: str = ""
    supabase_url: str = "https://ydmaxcgqtrshlguemucy.supabase.co"
    max_invites_per_day: int = 10
    invite_expiry_days: int = 7
    cors_origins: str = "http://localhost:5173"

    # Skill level values (proposed design choice)
    level_beginner: float = 0.4
    level_intermediate: float = 0.7
    level_advanced: float = 1.0

    # Matching weights (proposed design choices; must add up to 1.0)
    w_skill: float = 0.25
    w_gap: float = 0.25
    w_role: float = 0.15
    w_availability: float = 0.15
    w_interest: float = 0.10
    w_experience: float = 0.10

    @model_validator(mode="after")
    def _check(self):
        total = (self.w_skill + self.w_gap + self.w_role + self.w_availability
                 + self.w_interest + self.w_experience)
        if abs(total - 1.0) > 1e-9:
            raise ValueError(f"Matching weights must add up to 1.0 (got {total:.4f})")
        if self.auth_mode not in ("dev", "supabase"):
            raise ValueError("AUTH_MODE must be 'dev' or 'supabase'")
        return self

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def level_values(self) -> dict[str, float]:
        return {
            "beginner": self.level_beginner,
            "intermediate": self.level_intermediate,
            "advanced": self.level_advanced,
        }

    @property
    def base_weights(self) -> dict[str, float]:
        return {
            "skill": self.w_skill,
            "gap": self.w_gap,
            "role": self.w_role,
            "availability": self.w_availability,
            "interest": self.w_interest,
            "experience": self.w_experience,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()

"""Application settings.

All configuration comes from environment variables (or backend/.env).
Secrets such as API keys live ONLY here on the server - never in frontend code.
"""
import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/ folder (this file is backend/app/config.py)
BASE_DIR = Path(__file__).resolve().parent.parent
# Where the database and uploaded files live. Tests point this at a temporary
# folder (AMBER_DATA_DIR) so they never touch your real demo data.
DATA_DIR = Path(os.environ.get("AMBER_DATA_DIR") or BASE_DIR / "data")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    app_name: str = "Amber Computer"
    demo_mode: bool = True

    database_url: str = f"sqlite:///{(DATA_DIR / 'amber.db').as_posix()}"

    llm_provider: str = "demo"  # demo | gemini | openai | anthropic
    llm_model: str = ""
    gemini_api_key: str = ""
    openai_api_key: str = ""
    anthropic_api_key: str = ""

    cors_origins: str = "http://localhost:5173"

    # Pause between plan steps so people can follow progress in the UI.
    # The work itself is real; this only paces it. Set 0 for full speed.
    step_delay_seconds: float = 1.0
    max_step_attempts: int = 2
    # How often the background scheduler wakes up (seconds). 0 = no scheduler thread (tests call tick()).
    scheduler_tick_seconds: float = 5.0

    # Specialists that run as a separate service (python -m app.remote.server). Empty = run them
    # in-process through the same contract check. See app/remote/client.py.
    specialist_service_url: str = ""
    specialist_timeout: float = 5.0   # seconds to wait for one answer
    specialist_attempts: int = 3      # tries before Amber gives up and asks a person

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()

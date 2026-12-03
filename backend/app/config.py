"""Settings read from environment variables (and an optional .env file).

Read on every call, not cached, so tests can change the environment safely.
The API key is only ever checked for presence here. It is never returned to a client.
"""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


AI_TASKS = ("judge", "critic", "writer", "translate", "research", "extract")
DEFAULT_MODEL = "claude-sonnet-5-5"


@dataclass(frozen=True)
class Settings:
    anthropic_api_key: str
    database_url: str
    frontend_origin: str
    ai_model: str = DEFAULT_MODEL
    ai_timeout_seconds: float = 90.0
    ai_task_models: tuple = ()          # ((task, model), ...) overrides from the environment
    ai_search_tool: str = "web_search_20250305"
    app_env: str = "local"                      # "local" on a laptop, "production" when hosted
    ai_daily_call_limit: int = 150              # 0 means no limit. Protects the key if a public link is shared
    frontend_origins: tuple = ("http://localhost:3000",)
    allow_demo_reset: bool = False              # lets anyone with the link clear the whole queue. Off unless switched on on purpose
    scratch_ttl_hours: int = 6                  # an unsaved demo copy is removed after this many hours

    def model_for(self, task: str) -> str:
        """One model per task. Each can be changed in .env without touching code (see .env.example)."""
        return dict(self.ai_task_models).get(task, self.ai_model)

    @property
    def hosted(self) -> bool:
        return self.app_env != "local"

    @property
    def ai_enabled(self) -> bool:
        return bool(self.anthropic_api_key.strip())


def _seconds(raw: str, default: float) -> float:
    try:
        value = float(raw)
        return value if 5 <= value <= 600 else default
    except ValueError:
        return default


def _origins(raw: str) -> tuple:
    """One or more web addresses, separated by commas. A trailing slash is removed, because browsers send none."""
    found = tuple(o.strip().rstrip("/") for o in raw.split(",") if o.strip())
    return found or ("http://localhost:3000",)


def _limit(raw: str, default: int) -> int:
    try:
        value = int(raw)
        return value if 0 <= value <= 100_000 else default
    except ValueError:
        return default


def get_settings() -> Settings:
    overrides = tuple((t, os.environ[f"AI_MODEL_{t.upper()}"].strip()) for t in AI_TASKS
                      if os.environ.get(f"AI_MODEL_{t.upper()}", "").strip())
    return Settings(
        anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY", ""),
        database_url=os.environ.get("DATABASE_URL", "sqlite:///./data/app.db"),
        frontend_origin=os.environ.get("FRONTEND_ORIGIN", "http://localhost:3000"),
        ai_model=os.environ.get("AI_MODEL", "").strip() or DEFAULT_MODEL,
        ai_timeout_seconds=_seconds(os.environ.get("AI_TIMEOUT_SECONDS", ""), 90.0),
        ai_task_models=overrides,
        ai_search_tool=os.environ.get("AI_SEARCH_TOOL", "").strip() or "web_search_20250305",
        app_env=os.environ.get("APP_ENV", "").strip().lower() or "local",
        ai_daily_call_limit=_limit(os.environ.get("AI_DAILY_CALL_LIMIT", ""), 150),
        frontend_origins=_origins(os.environ.get("FRONTEND_ORIGIN", "http://localhost:3000")),
        allow_demo_reset=os.environ.get("ALLOW_DEMO_RESET", "").strip().lower() in ("1", "true", "yes"),
        scratch_ttl_hours=max(1, min(168, _limit(os.environ.get("SCRATCH_TTL_HOURS", ""), 6))),
    )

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


@dataclass(frozen=True)
class Settings:
    anthropic_api_key: str
    database_url: str
    frontend_origin: str

    @property
    def ai_enabled(self) -> bool:
        return bool(self.anthropic_api_key.strip())


def get_settings() -> Settings:
    return Settings(
        anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY", ""),
        database_url=os.environ.get("DATABASE_URL", "sqlite:///./data/app.db"),
        frontend_origin=os.environ.get("FRONTEND_ORIGIN", "http://localhost:3000"),
    )

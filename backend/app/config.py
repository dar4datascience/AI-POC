from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Check both the repo root and backend/ so the app works regardless of cwd.
_ENV_CANDIDATES = [
    Path(__file__).resolve().parents[2] / ".env",
    Path(__file__).resolve().parents[1] / ".env",
]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(p) for p in _ENV_CANDIDATES if p.exists()] or None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    default_model: str = "openai/gpt-oss-20b"
    app_name: str = "AI-POC Agentic Stack Showcase"
    app_url: str = "http://localhost:5173"
    sqlite_db_path: str = "data/langgraph_checkpoints.db"
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    ]

    def has_api_key(self) -> bool:
        return bool(self.openrouter_api_key.strip())

    def openrouter_headers(self) -> dict[str, str]:
        return {
            "HTTP-Referer": self.app_url,
            "X-OpenRouter-Title": self.app_name,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()

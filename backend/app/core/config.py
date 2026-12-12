"""Application configuration via environment variables (12-factor)."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Application
    app_name: str = "RepoMind"
    debug: bool = True
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # Database (SQLite default; set DATABASE_URL for PostgreSQL)
    database_url: str = f"sqlite:///{(BASE_DIR / 'repomind.db').as_posix()}"

    # Security
    jwt_secret: str = "CHANGE-ME-in-production-use-a-long-random-string"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 14

    # Repository ingestion limits
    repo_max_size_mb: int = 100
    repo_max_file_count: int = 5000
    repo_max_file_size_kb: int = 512
    repo_processing_timeout_seconds: int = 600

    # Workspace for cloned/downloaded repositories
    workspace_dir: str = str(BASE_DIR / "workspace")

    # GitHub
    github_api_base: str = "https://api.github.com"
    github_codeload_base: str = "https://codeload.github.com"
    github_token: str = ""  # optional; raises unauthenticated rate limits

    # AI providers
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5-coder:7b"
    cloud_ai_enabled: bool = False  # hard kill-switch for all cloud providers
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    groq_api_key: str = ""
    # llama-3.3-70b-versatile was retired by Groq; override with GROQ_MODEL if needed
    groq_model: str = "llama-3.1-8b-instant"
    mistral_api_key: str = ""
    mistral_model: str = "mistral-small-latest"

    # Assistant guardrails
    assistant_max_context_chars: int = 24000
    assistant_max_chunks: int = 12
    assistant_timeout_seconds: int = 90


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

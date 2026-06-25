"""Settings (from .env) AND the single app-wide logging configuration.

Everything in the app imports `settings` from here and gets its logger via
`get_logger(__name__)`, so format/level are uniform across app, agents, and tools.
"""

from __future__ import annotations

import logging
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- LLM (Google GenAI) ---------------------------------------------------
    google_api_key: str = Field(default="", description="Google GenAI / Gemini API key")
    default_model: str = Field(default="gemini-2.5-flash-lite")

    # Models the evaluation matrix runs every case against. Swap here, no code change.
    eval_models: list[str] = Field(
        default=["gemini-3-flash-lite", "gemini-2.5-flash-lite"]
    )
    # Stronger model used by the LLM-as-judge so the grader is not the weak link.
    judge_model: str = Field(default="gemini-2.5-flash")

    # --- Atlassian (real testing instance) ------------------------------------
    jira_url: str = Field(default="")
    jira_email: str = Field(default="")
    jira_api_token: str = Field(default="")

    confluence_url: str = Field(default="")
    confluence_email: str = Field(default="")
    confluence_api_token: str = Field(default="")

    # --- Logging --------------------------------------------------------------
    log_level: str = Field(default="INFO")

    @property
    def atlassian_configured(self) -> bool:
        return bool(self.jira_url and self.jira_api_token and self.confluence_url)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()


_LOGGING_CONFIGURED = False


def _configure_logging() -> None:
    global _LOGGING_CONFIGURED
    if _LOGGING_CONFIGURED:
        return
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    )
    _LOGGING_CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    """The only logger factory in the app. Configures logging once, lazily."""
    _configure_logging()
    return logging.getLogger(name)

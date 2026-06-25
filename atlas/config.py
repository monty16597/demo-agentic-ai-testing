"""Settings (from .env) AND the single app-wide logging configuration.

Everything in the app imports `settings` from here and gets its logger via
`get_logger(__name__)`, so format/level are uniform across app, agents, and tools.
"""

from __future__ import annotations

import logging
import os
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Which env file to load. Defaults to `.env`; set ENV_FILE=.env.test to point the app
    # (or the test suite) at the dedicated testing instance.
    model_config = SettingsConfigDict(
        env_file=os.getenv("ENV_FILE", ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    # --- LLM ------------------------------------------------------------------
    google_api_key: str = Field(default="", description="Google GenAI / Gemini API key")

    # The application's THREE models — each agent is configured independently, so you can
    # mix providers (e.g. a strong orchestrator + cheap specialists). A model id may carry
    # a provider prefix: bare names are Google, "ollama:<model>" runs locally.
    orchestrator_model: str = Field(default="gemini-2.5-flash-lite")
    jira_model: str = Field(default="gemini-2.5-flash-lite")
    confluence_model: str = Field(default="gemini-2.5-flash-lite")

    # The TEST EVALUATION model — the LLM-as-judge that grades answers while tests run.
    # Keep this a strong, fixed model so grading stays consistent across app-model profiles.
    eval_model: str = Field(default="gemini-2.5-flash")

    # K — how many times each behaviour scenario runs, to measure determinism. Tunable via
    # TEST_RUNS in the env file, or per-run with `pytest --runs N`.
    test_runs: int = Field(default=3)

    # Where a local Ollama server is listening (used for any "ollama:" model id).
    ollama_base_url: str = Field(default="http://localhost:11434")

    # --- Atlassian (real testing instance) ------------------------------------
    jira_url: str = Field(default="")
    jira_email: str = Field(default="")
    jira_api_token: str = Field(default="")

    confluence_url: str = Field(default="")
    confluence_email: str = Field(default="")
    confluence_api_token: str = Field(default="")

    # The Jira project the end-to-end test targets.
    jira_project_key: str = Field(default="ETB")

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

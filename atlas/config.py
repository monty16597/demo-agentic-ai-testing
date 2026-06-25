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

    # --- LLM (Google GenAI) ---------------------------------------------------
    google_api_key: str = Field(default="", description="Google GenAI / Gemini API key")
    default_model: str = Field(default="gemini-2.5-flash-lite")

    # Models the evaluation MATRIX runs every case against.
    #
    # PIN EXACT SNAPSHOTS, NOT "latest" ALIASES. A silent provider-side model update is
    # the most common cause of a green suite suddenly going red. Where Gemini exposes a
    # dated/versioned id (e.g. "gemini-2.5-flash-lite-preview-09-2025"), prefer it over
    # the rolling alias so a baseline only changes when YOU change this line.
    eval_models: list[str] = Field(
        default=["gemini-2.5-flash-lite", "gemini-2.5-flash"]
    )
    # Stronger model used by the LLM-as-judge so the grader is not the weak link.
    # Also pin this — the judge IS a gate; a judge that silently changes corrupts baselines.
    judge_model: str = Field(default="gemini-2.5-flash")

    # K — the number of "test instances": how many times each behaviour scenario is run.
    # A model is stochastic, so one run proves little; running K times and measuring the
    # pass RATE reveals how deterministic the agent's behaviour actually is. User-tunable
    # via TEST_RUNS in .env, or per-run with `pytest --runs N`.
    test_runs: int = Field(default=3)

    # --- Atlassian (real testing instance) ------------------------------------
    jira_url: str = Field(default="")
    jira_email: str = Field(default="")
    jira_api_token: str = Field(default="")

    confluence_url: str = Field(default="")
    confluence_email: str = Field(default="")
    confluence_api_token: str = Field(default="")

    # Identifiers of the instance the agent/tests target. The dev `.env` points at your
    # working instance; `.env.test` (loaded automatically by the test suite) overrides
    # these to the dedicated TESTING board/space/page.
    jira_project_key: str = Field(default="ETB")
    jira_board: str = Field(default="Engineering-Testing-Board")
    confluence_space: str = Field(default="Engineering-Testing-Wiki")
    confluence_page: str = Field(default="Engineering Testing Home")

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

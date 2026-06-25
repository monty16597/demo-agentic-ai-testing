"""Core glue: assemble the orchestrator and expose a single `run()` the interface calls."""

from __future__ import annotations

from atlas.callbacks import CostCallback
from atlas.config import get_logger
from atlas.db import get_checkpointer
from atlas.helpers import last_message_text
from atlas.subsystems.atlassian_subsystem import build_orchestrator

log = get_logger("atlas.run")


def run(message: str, *, thread_id: str = "cli", model: str | None = None) -> str:
    """Process one user message through the orchestrator and return its final answer.

    Reuse the same `thread_id` to continue a conversation (the checkpointer rehydrates
    prior state). `model` lets callers (e.g. the eval matrix) pick the LLM.
    """
    checkpointer = get_checkpointer()
    agent = build_orchestrator(model, checkpointer=checkpointer)
    config = {
        "configurable": {"thread_id": thread_id},
        "callbacks": [CostCallback()],
    }
    log.info("▶ [thread=%s model=%s] user input: %s", thread_id, model or "default", message)
    result = agent.invoke(
        {"messages": [{"role": "user", "content": message}]}, config=config
    )
    answer = last_message_text(result)
    log.info("■ [thread=%s] final answer: %s", thread_id, answer)
    return answer


def main() -> None:
    """Entry point for `uv run demo-agentic-testing` — delegates to the CLI interface."""
    from app.cli.main import cli

    cli()

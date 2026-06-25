"""Build the orchestrator. Same four-file contract as a specialist — it just imports a
different `tools` (its specialists instead of leaf tools)."""

from __future__ import annotations

from pathlib import Path

from langchain.agents import create_agent

from atlas.config import settings
from atlas.llm import resolve_model
from atlas.middlewares import default_middleware

from .tools import build_tools

_PROMPT = (Path(__file__).parent / "prompt.txt").read_text()


def build_orchestrator(model=None, *, checkpointer=None, tools=None, middleware=None):
    # The orchestrator uses orchestrator_model; its specialists use THEIR OWN configured
    # models (build_tools builds them with their defaults) — three independent models.
    return create_agent(
        model=resolve_model(model or settings.orchestrator_model),
        tools=build_tools(checkpointer=checkpointer) if tools is None else tools,
        system_prompt=_PROMPT,
        middleware=default_middleware("orchestrator") if middleware is None else middleware,
        checkpointer=checkpointer,
        name="orchestrator",
    )

"""Build the Confluence specialist agent. Prompt from prompt.txt, tools from tools.py."""

from __future__ import annotations

from pathlib import Path

from langchain.agents import create_agent

from atlas.config import settings
from atlas.llm import resolve_model
from atlas.middlewares import default_middleware

from .tools import TOOLS

_PROMPT = (Path(__file__).parent / "prompt.txt").read_text()


def build_confluence_agent(model=None, *, checkpointer=None, tools=None, middleware=None):
    return create_agent(
        model=resolve_model(model or settings.confluence_model),
        tools=TOOLS if tools is None else tools,
        system_prompt=_PROMPT,
        middleware=default_middleware("confluence_agent") if middleware is None else middleware,
        checkpointer=checkpointer,
        name="confluence_agent",
    )

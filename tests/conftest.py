"""Shared evaluation harness: skip-gates, trajectory capture, and a fake model.

Two evaluation styles live under tests/:

* `code_eval/`  — REAL LLM + MOCKED tools. We assert on the agent's *trajectory*
  (which tools, in what order, with what arguments). Needs only GOOGLE_API_KEY.
* `llm_judge/`  — REAL LLM + REAL tools (testing infra). An LLM judge grades the final
  answer. Needs GOOGLE_API_KEY and, for tool-executing cases, Atlassian creds.
"""

from __future__ import annotations

import os
import uuid

import pytest

from atlas.callbacks import TrajectoryCallback
from atlas.config import settings
from atlas.helpers import last_message_text

# --- skip gates --------------------------------------------------------------
HAS_LLM = bool(os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or settings.google_api_key)

requires_llm = pytest.mark.skipif(
    not HAS_LLM, reason="set GOOGLE_API_KEY to run LLM-backed evaluations"
)
requires_atlassian = pytest.mark.skipif(
    not settings.atlassian_configured,
    reason="set JIRA_*/CONFLUENCE_* in .env to run end-to-end tool execution",
)


# --- trajectory capture ------------------------------------------------------
def run_capturing(agent, message: str, *, thread_id: str | None = None):
    """Invoke an agent and capture (final_text, TrajectoryCallback).

    A unique thread_id per call keeps the in-memory checkpointer from leaking state
    between independent test cases.
    """
    cb = TrajectoryCallback()
    config = {
        "configurable": {"thread_id": thread_id or f"test-{uuid.uuid4().hex[:8]}"},
        "callbacks": [cb],
    }
    result = agent.invoke(
        {"messages": [{"role": "user", "content": message}]}, config=config
    )
    return last_message_text(result), cb


@pytest.fixture
def capture():
    """Expose run_capturing as a fixture for readability in tests."""
    return run_capturing


# --- a fake model (for tests that must run with NO API key) ------------------
@pytest.fixture
def fake_model():
    """A canned chat model — used to prove the pre-model guardrail blocks before any
    real model call, deterministically and offline. Supports `bind_tools` (returns
    itself) so it can sit inside a tool-bound agent without hitting the network."""
    from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
    from langchain_core.messages import AIMessage

    class ToolBindableFakeModel(GenericFakeChatModel):
        def bind_tools(self, tools, **kwargs):  # no-op: the fake never calls tools
            return self

    return ToolBindableFakeModel(
        messages=iter([AIMessage(content="(the model should never be reached)")] * 50)
    )

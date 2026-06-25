"""Shared test helpers for both evaluation methods.

This file is deliberately tiny. It gives every test two things:

1. `run_agent(agent, message)` — run an agent once and return BOTH the final answer
   text AND a record of every tool the agent called (the "trajectory"). Method 1 asserts
   on the trajectory; Method 2 asserts on the answer.

2. Skip-gates — most tests need a real model (and some need real Atlassian creds). When
   those aren't configured, the tests SKIP with a clear reason instead of failing, so the
   suite is runnable for anyone reading along.
"""

from __future__ import annotations

import os
import uuid

import pytest

from atlas.callbacks import TrajectoryCallback
from atlas.config import settings
from atlas.helpers import last_message_text

# --- skip-gates --------------------------------------------------------------
# A real Gemini key is needed to run the agent at all.
HAS_LLM = bool(os.getenv("GOOGLE_API_KEY") or settings.google_api_key)
# Real Atlassian creds are needed only by Method 2's end-to-end "answer quality" test.
HAS_ATLASSIAN = settings.atlassian_configured

requires_llm = pytest.mark.skipif(not HAS_LLM, reason="set GOOGLE_API_KEY to run")
requires_atlassian = pytest.mark.skipif(
    not HAS_ATLASSIAN, reason="set JIRA_*/CONFLUENCE_* in .env(.test) to run end-to-end"
)


def run_agent(agent, message: str):
    """Run `agent` on `message` once and return `(answer_text, trajectory)`.

    `trajectory` is a TrajectoryCallback: it recorded, in order, every tool the agent
    called and the arguments it passed. Read it with:
        trajectory.tool_names          -> ["search_jira_issues", "get_jira_issue"]
        trajectory.args_for("search_jira_issues")  -> [{"jql": "..."}]
    """
    trajectory = TrajectoryCallback()
    config = {
        # a fresh thread id per run keeps the in-memory checkpointer from mixing state
        "configurable": {"thread_id": f"test-{uuid.uuid4().hex[:8]}"},
        "callbacks": [trajectory],
    }
    result = agent.invoke({"messages": [{"role": "user", "content": message}]}, config=config)
    return last_message_text(result), trajectory

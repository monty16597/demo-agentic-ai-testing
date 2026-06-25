"""Shared test helpers for both evaluation methods.

This file is deliberately tiny. It gives every test these things:

1. `run_agent(agent, message)` — run an agent once and return BOTH the final answer
   text AND a record of every tool the agent called (the "trajectory"). Method 1 asserts
   on the trajectory; Method 2 asserts on the answer.

2. `repeat` — run a behaviour scenario K times and measure its DETERMINISM. K (the number
   of "test instances") comes from `pytest --runs N`, else `TEST_RUNS` in .env, else 3.
   Each scenario's pass-rate is recorded into reports/determinism.md.

3. Skip-gates — most tests need a real model (and some need real Atlassian creds). When
   those aren't configured, the tests SKIP with a clear reason instead of failing, so the
   suite is runnable for anyone reading along.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass, field

import pytest

from atlas.callbacks import TrajectoryCallback
from atlas.config import settings
from atlas.helpers import last_message_text
from tests import reporting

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


# --- behaviour determinism: run each scenario K times ------------------------
def pytest_addoption(parser):
    # Lets the user set K on the command line: `pytest --runs 10`.
    parser.addoption(
        "--runs", type=int, default=None,
        help="K — number of times to run each behaviour scenario (default: TEST_RUNS or 3)",
    )


@dataclass
class ScenarioResult:
    """Outcome of running one scenario K times."""
    k: int
    passes: int
    failures: list[str] = field(default_factory=list)

    @property
    def rate(self) -> float:
        return self.passes / self.k if self.k else 0.0

    @property
    def deterministic(self) -> bool:
        return self.passes in (0, self.k)


@pytest.fixture
def repeat(request):
    """Return a `run(scenario, label, model)` that executes `scenario` K times.

    `scenario` is a no-argument function that runs the agent and asserts the desired
    behaviour. We run it K times, count how many passed, record the result for the
    determinism report, and hand back a ScenarioResult so the test can set its own bar
    (e.g. require 100% for safety, or a lower threshold as a flakiness budget).
    """
    k = request.config.getoption("--runs") or settings.test_runs

    def run(scenario, *, label: str, model: str | None = None) -> ScenarioResult:
        passes, failures = 0, []
        for _ in range(k):
            try:
                scenario()
                passes += 1
            except AssertionError as exc:
                failures.append(str(exc))
        reporting.record(scenario=label, model=model, passes=passes, k=k)
        return ScenarioResult(k=k, passes=passes, failures=failures)

    return run


def pytest_sessionfinish(session, exitstatus):
    # Write reports/determinism.md once all tests have run.
    reporting.write_report()

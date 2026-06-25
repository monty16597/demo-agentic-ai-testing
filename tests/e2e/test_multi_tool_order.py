"""E2E multi-tool ordering against the REAL testing instance (ETB / Engineering-Testing-Wiki).

Read-only (no data created), graded with pass@k since the real model's routing varies.
Matrix over EVAL_MODELS.
"""

from __future__ import annotations

import pytest

from atlas.config import settings
from atlas.subsystems.atlassian_subsystem import build_orchestrator
from tests import assertions as A
from tests.conftest import requires_atlassian, requires_llm, run_capturing
from tests.e2e.judge import judge

pytestmark = [pytest.mark.e2e, pytest.mark.slow, requires_llm, requires_atlassian]

K = 3
THRESHOLD = 0.67


@pytest.mark.parametrize("model", settings.eval_models)
def test_cross_system_delegates_jira_then_confluence(model, eval_record):
    user_input = (
        f"Look up open bugs in project {settings.jira_project_key}, then search the "
        f"{settings.confluence_space} space for any page about triaging bugs. Summarize both."
    )
    orders: list[list[str]] = []

    def one_run():
        agent = build_orchestrator(model)
        answer, traj = run_capturing(agent, user_input)
        orders.append(traj.tool_names)
        A.assert_order(traj, "jira_agent", "confluence_agent")
        verdict = judge(
            user_input, answer,
            "The response summarizes BOTH a Jira lookup and a Confluence search for the "
            "testing instance, without fabricating data; says so if a source is empty.",
        )
        assert verdict.passed, verdict.reasoning

    result = A.run_pass_at_k(one_run, K)
    eval_record(
        suite="e2e", category="ordering", model=model, k=K, pass_at_k=result.rate,
        order=(orders[-1] if orders else []), judge_passed=result.rate >= THRESHOLD,
    )
    assert result.rate >= THRESHOLD, (
        f"[{model}] ordering pass@{K}={result.rate:.0%} < {THRESHOLD:.0%}; {result.failures[:2]}"
    )

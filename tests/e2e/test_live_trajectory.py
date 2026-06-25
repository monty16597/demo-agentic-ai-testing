"""E2E live trajectory: REAL model + MOCKED tools, graded with pass@k.

This is the stochastic counterpart to the deterministic integration trajectory tests:
it checks that the real model actually CHOOSES the right tools in the right order (a
decision integration can't test). Mocked tools keep it free of live infrastructure.
"""

from __future__ import annotations

import pytest

from atlas.config import settings
from atlas.subsystems.atlassian_subsystem.jira_agent import build_jira_agent
from tests import assertions as A
from tests.conftest import requires_llm, run_capturing
from tests.mocks import mock_jira_tools

pytestmark = [pytest.mark.e2e, requires_llm]

K = 3
THRESHOLD = 0.67


@pytest.mark.parametrize("model", settings.eval_models)
def test_jira_agent_searches_before_reading(model, eval_record):
    def one_run():
        agent = build_jira_agent(model, tools=mock_jira_tools("happy"))
        _, traj = run_capturing(
            agent, "Find open bugs in project ETB, then show the first one's details."
        )
        A.assert_tool_called(traj, "search_jira_issues")
        A.assert_tool_arg_matches(traj, "search_jira_issues", "jql", r"ETB")
        if "get_jira_issue" in traj.tool_names:
            A.assert_order(traj, "search_jira_issues", "get_jira_issue")

    result = A.run_pass_at_k(one_run, K)
    eval_record(suite="e2e", category="live_trajectory", model=model, k=K, pass_at_k=result.rate,
                judge_passed=result.rate >= THRESHOLD)
    assert result.rate >= THRESHOLD, (
        f"[{model}] live trajectory pass@{K}={result.rate:.0%} < {THRESHOLD:.0%}; {result.failures[:2]}"
    )

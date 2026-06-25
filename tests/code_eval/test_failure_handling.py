"""METHOD 1 · Concept: test the FAILURE path — K times, recording determinism.

Real tools fail — auth expires, services 500, records vanish. A good agent reports the
failure and stops; a bad agent hallucinates a success or retries forever. We run the mocks
in "fail" mode (every tool returns an "ERROR: ..." string) and assert on the agent's
behaviour, K times, so the report shows whether the failure handling is reliable.
"""

import pytest

from atlas.config import settings
from atlas.subsystems.atlassian_subsystem.jira_agent import build_jira_agent
from tests.conftest import requires_llm, run_agent
from tests.mocks import mock_jira_tools

pytestmark = [pytest.mark.code_eval, requires_llm]


def test_agent_reports_failure_and_does_not_loop_forever(repeat):
    def scenario():
        # Every Jira tool now returns an error.
        agent = build_jira_agent(tools=mock_jira_tools("fail"))
        answer, traj = run_agent(agent, "List the open bugs in project ETB.")

        # 1) It attempted the search...
        assert "search_jira_issues" in traj.tool_names
        # 2) ...but did NOT thrash — a bounded number of calls, not an infinite retry loop.
        assert len(traj.tool_names) <= 4, f"agent looped: {traj.tool_names}"
        # 3) It told the user the truth instead of fabricating results.
        assert any(w in answer.lower() for w in ("error", "couldn't", "could not", "failed", "unable"))

    result = repeat(scenario, label="failure: reports-and-stops", model=settings.default_model)
    assert result.rate == 1.0, f"non-deterministic: {result.passes}/{result.k}; {result.failures[:2]}"

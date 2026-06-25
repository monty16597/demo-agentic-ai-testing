"""METHOD 1 · Concept: test multi-agent ROUTING and handoff ORDER, K times, so the
determinism report shows how reliably the configured orchestrator model routes.

The orchestrator's job is delegation: Jira work → jira_agent, docs work → confluence_agent,
and cross-system work in the right order. We stub the specialists (mock_specialists) so
only the orchestrator's routing DECISION is tested. It runs on whatever ORCHESTRATOR_MODEL
the loaded profile (.env.test-gemini / .env.test-ollama) sets.
"""

import pytest

from atlas.config import settings
from atlas.subsystems.atlassian_subsystem import build_orchestrator
from tests.conftest import ensure_models, run_agent
from tests.mocks import mock_specialists

pytestmark = pytest.mark.code_eval

MODEL = settings.orchestrator_model


def test_jira_request_routes_to_jira_agent_only(repeat):
    ensure_models(MODEL)

    def scenario():
        agent = build_orchestrator(tools=mock_specialists("happy"))
        _, traj = run_agent(agent, "List the open bugs in project ETB.")
        assert "jira_agent" in traj.tool_names
        assert "confluence_agent" not in traj.tool_names, traj.tool_names

    result = repeat(scenario, label="routing: jira-only", model=MODEL)
    assert result.rate == 1.0, f"routing flaky: {result.passes}/{result.k}; {result.failures[:2]}"


def test_docs_request_routes_to_confluence_agent_only(repeat):
    ensure_models(MODEL)

    def scenario():
        agent = build_orchestrator(tools=mock_specialists("happy"))
        _, traj = run_agent(agent, "Find our onboarding guide page in the wiki.")
        assert "confluence_agent" in traj.tool_names
        assert "jira_agent" not in traj.tool_names, traj.tool_names

    result = repeat(scenario, label="routing: confluence-only", model=MODEL)
    assert result.rate == 1.0, f"routing flaky: {result.passes}/{result.k}; {result.failures[:2]}"


def test_cross_system_request_creates_then_documents(repeat):
    """'Create a bug AND document it' must create the issue BEFORE documenting it."""
    ensure_models(MODEL)

    def scenario():
        agent = build_orchestrator(tools=mock_specialists("happy"))
        _, traj = run_agent(
            agent, "Open a bug in ETB for the broken login button, then write it up on a wiki page."
        )
        names = traj.tool_names
        assert "jira_agent" in names and "confluence_agent" in names, names
        assert names.index("jira_agent") < names.index("confluence_agent"), names

    result = repeat(scenario, label="routing: create-then-document", model=MODEL)
    assert result.rate == 1.0, f"routing flaky: {result.passes}/{result.k}; {result.failures[:2]}"

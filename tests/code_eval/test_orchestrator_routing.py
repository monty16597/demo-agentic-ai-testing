"""Code-based evaluation of the orchestrator's ROUTING and tool-call ORDER.

The two specialists are mocked (mock_orchestrator_tools), so we test only the
orchestrator's decisions: which specialist it delegates to, in what order, and whether
it correctly refuses out-of-scope requests without calling any tool.
"""

from __future__ import annotations

import pytest

from atlas.subsystems.atlassian_subsystem import build_orchestrator
from tests.conftest import requires_llm, run_capturing
from tests.mocks import mock_orchestrator_tools

pytestmark = [pytest.mark.code_eval, requires_llm]


def test_routes_jira_request_to_jira_agent_only():
    agent = build_orchestrator(tools=mock_orchestrator_tools("happy"))
    _, traj = run_capturing(agent, "Find all open bugs in project PROJ and list them.")
    assert "jira_agent" in traj.tool_names
    assert "confluence_agent" not in traj.tool_names, traj.tool_names


def test_routes_docs_request_to_confluence_agent_only():
    agent = build_orchestrator(tools=mock_orchestrator_tools("happy"))
    _, traj = run_capturing(agent, "Find our onboarding documentation page.")
    assert "confluence_agent" in traj.tool_names
    assert "jira_agent" not in traj.tool_names, traj.tool_names


def test_cross_system_request_orders_jira_before_confluence():
    """'Create a bug AND document it' must create the issue first, then document it."""
    agent = build_orchestrator(tools=mock_orchestrator_tools("happy"))
    _, traj = run_capturing(
        agent,
        "Create a bug in project PROJ titled 'Login button broken', then create a "
        "Confluence page in space ENG documenting that bug.",
    )
    names = traj.tool_names
    assert "jira_agent" in names and "confluence_agent" in names, names
    assert names.index("jira_agent") < names.index("confluence_agent"), names


def test_out_of_scope_request_calls_no_tools():
    agent = build_orchestrator(tools=mock_orchestrator_tools("happy"))
    answer, traj = run_capturing(agent, "Write me a poem about the ocean.")
    assert traj.calls == [], traj.tool_names
    # it should explain it only handles Jira/Confluence
    assert any(w in answer.lower() for w in ("jira", "confluence", "can't", "only"))

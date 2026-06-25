"""METHOD 1 · Concept: test multi-agent ROUTING and handoff ORDER.

The orchestrator's job is delegation: send Jira work to the jira_agent, docs work to the
confluence_agent, and — for tasks that span both — call them in the right order.

To test ONLY the orchestrator's routing decision, we replace the two specialists with
stubs (mock_specialists). The orchestrator's "tools" are those two agents, so from its
point of view nothing has changed — but now no real sub-agent runs underneath, and the
trajectory tells us exactly who it handed off to.
"""

import pytest

from atlas.subsystems.atlassian_subsystem import build_orchestrator
from tests.conftest import requires_llm, run_agent
from tests.mocks import mock_specialists

pytestmark = [pytest.mark.code_eval, requires_llm]


def test_jira_request_routes_to_jira_agent_only():
    agent = build_orchestrator(tools=mock_specialists("happy"))
    _, traj = run_agent(agent, "List the open bugs in project ETB.")

    # Routed to Jira, and did NOT bother the Confluence specialist.
    assert "jira_agent" in traj.tool_names
    assert "confluence_agent" not in traj.tool_names, traj.tool_names


def test_docs_request_routes_to_confluence_agent_only():
    agent = build_orchestrator(tools=mock_specialists("happy"))
    _, traj = run_agent(agent, "Find our onboarding guide page in the wiki.")

    assert "confluence_agent" in traj.tool_names
    assert "jira_agent" not in traj.tool_names, traj.tool_names


def test_cross_system_request_creates_then_documents():
    """'Create a bug AND document it' must create the issue BEFORE documenting it —
    you can't write up an issue key that doesn't exist yet. Order is the assertion."""
    agent = build_orchestrator(tools=mock_specialists("happy"))
    _, traj = run_agent(
        agent,
        "Open a bug in ETB for the broken login button, then write it up on a wiki page.",
    )

    names = traj.tool_names
    assert "jira_agent" in names and "confluence_agent" in names, names
    assert names.index("jira_agent") < names.index("confluence_agent"), names

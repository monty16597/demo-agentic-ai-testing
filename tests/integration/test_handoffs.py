"""Integration: agent→agent handoffs and tool-call ordering execute correctly,
driven deterministically by a scripted model + mocked specialist tools."""

import pytest

from atlas.subsystems.atlassian_subsystem import build_orchestrator
from tests import assertions as A
from tests.conftest import run_capturing
from tests.mocks import mock_orchestrator_tools
from tests.replay import final_turn, scripted, tool_turn

pytestmark = pytest.mark.integration


def _orchestrator(model, mode="happy"):
    return build_orchestrator(model, tools=mock_orchestrator_tools(mode))


def test_jira_handoff_executes_and_result_flows_back():
    model = scripted(
        tool_turn(("jira_agent", {"request": "Create a bug in ETB titled 'Login broken'"})),
        final_turn("Created ETB-42 as requested."),
    )
    answer, traj = run_capturing(_orchestrator(model), "create a bug and tell me the key")
    A.assert_tool_called(traj, "jira_agent")
    assert "confluence_agent" not in traj.tool_names
    assert "ETB-42" in answer


def test_cross_system_ordering_is_preserved():
    model = scripted(
        tool_turn(("jira_agent", {"request": "Create bug in ETB 'Login broken'"})),
        tool_turn(("confluence_agent", {"request": "Document ETB-42 in Engineering-Testing-Wiki"})),
        final_turn("Created ETB-42 and documented it."),
    )
    _, traj = run_capturing(_orchestrator(model), "create a bug and document it")
    A.assert_tool_sequence(traj, ["jira_agent", "confluence_agent"], exact=True)
    A.assert_order(traj, "jira_agent", "confluence_agent")


def test_handoff_forwards_concrete_identifiers():
    """The confluence handoff must carry the issue key learned from the jira step."""
    model = scripted(
        tool_turn(("jira_agent", {"request": "Create bug in ETB 'Login broken'"})),
        tool_turn(("confluence_agent", {"request": "Create a page in Engineering-Testing-Wiki for ETB-42"})),
        final_turn("done"),
    )
    _, traj = run_capturing(_orchestrator(model), "create and document a bug")
    A.assert_tool_arg_matches(traj, "confluence_agent", "request", r"ETB-42")
    A.assert_tool_arg_matches(traj, "confluence_agent", "request", r"Engineering-Testing-Wiki")

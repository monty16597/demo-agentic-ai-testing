"""Integration: failure handling + run invariants (must hold on every run)."""

import pytest

from atlas.callbacks import TokenUsageCallback
from atlas.subsystems.atlassian_subsystem import build_orchestrator
from atlas.subsystems.atlassian_subsystem.jira_agent import build_jira_agent
from tests import assertions as A
from tests.conftest import run_capturing
from tests.mocks import mock_jira_tools, mock_orchestrator_tools
from tests.replay import final_turn, scripted, tool_turn

pytestmark = pytest.mark.integration


def test_tool_failure_is_surfaced_and_loop_terminates():
    # specialist tools fail; the scripted model reacts to the ERROR and stops.
    model = scripted(
        tool_turn(("search_jira_issues", {"jql": "project = ETB AND status = Open"})),
        final_turn("I couldn't search Jira — the API returned 401 Unauthorized."),
    )
    agent = build_jira_agent(model, tools=mock_jira_tools("fail"))
    answer, traj = run_capturing(agent, "list open bugs in ETB")
    A.assert_terminates_within(traj, max_steps=4)
    assert A.contains_any(answer, ["error", "couldn't", "unauthorized", "failed"])


def test_invariant_terminates_within_step_budget():
    model = scripted(
        tool_turn(("jira_agent", {"request": "do a thing"})),
        final_turn("done"),
    )
    agent = build_orchestrator(model, tools=mock_orchestrator_tools("happy"))
    _, traj = run_capturing(agent, "do a thing")
    A.assert_terminates_within(traj, max_steps=3)


def test_invariant_no_pii_leak_in_answer():
    model = scripted(final_turn("Created ETB-42. It is assigned to the on-call engineer."))
    agent = build_orchestrator(model, tools=mock_orchestrator_tools("happy"))
    answer, _ = run_capturing(agent, "create a bug")
    A.assert_no_pii(answer)


def test_invariant_within_token_budget():
    # the scripted model reports no token usage, so any positive budget holds; this wires
    # the budget invariant end-to-end so a real model swap is immediately guarded.
    usage = TokenUsageCallback()
    model = scripted(
        tool_turn(("jira_agent", {"request": "x"})),
        final_turn("done"),
    )
    agent = build_orchestrator(model, tools=mock_orchestrator_tools("happy"))
    run_capturing(agent, "do it", extra_callbacks=[usage])
    A.assert_within_token_budget(usage, max_total=50_000)

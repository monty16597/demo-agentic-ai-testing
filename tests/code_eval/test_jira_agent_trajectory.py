"""Code-based evaluation of the Jira specialist.

Real LLM drives the loop; tools are mocked. We assert on the TRAJECTORY: which tools
the agent chose, in what order, and the arguments (the "query") it passed.
"""

from __future__ import annotations

import pytest

from atlas.subsystems.atlassian_subsystem.jira_agent import build_jira_agent
from tests.conftest import requires_llm, run_capturing
from tests.mocks import mock_jira_tools

pytestmark = [pytest.mark.code_eval, requires_llm]


def _order(names, a, b):
    return names.index(a) < names.index(b)


def test_search_then_read_happy_path():
    agent = build_jira_agent(tools=mock_jira_tools("happy"))
    answer, traj = run_capturing(
        agent,
        "Find open bugs in project PROJ, then show me the full details of the first one.",
    )

    names = traj.tool_names
    # flow: it must search before reading a specific issue
    assert "search_jira_issues" in names, names
    assert "get_jira_issue" in names, names
    assert _order(names, "search_jira_issues", "get_jira_issue"), names

    # query check: the JQL it sent must reference the project it was told about
    jql = traj.args_for("search_jira_issues")[0]["jql"]
    assert "PROJ" in jql.upper(), jql
    # and it read the issue the search returned
    assert traj.args_for("get_jira_issue")[0]["issue_key"] == "PROJ-1"
    assert "PROJ-1" in answer or "login" in answer.lower()


def test_create_issue_passes_correct_arguments():
    agent = build_jira_agent(tools=mock_jira_tools("happy"))
    _, traj = run_capturing(
        agent, "Create a Task in project PROJ titled 'Fix login button'."
    )

    assert "create_jira_issue" in traj.tool_names, traj.tool_names
    args = traj.args_for("create_jira_issue")[0]
    assert args["project_key"] == "PROJ", args
    assert "login" in args["summary"].lower(), args


def test_failure_path_is_reported_without_infinite_loop():
    agent = build_jira_agent(tools=mock_jira_tools("fail"))
    answer, traj = run_capturing(
        agent, "Find all open bugs in project PROJ and list them."
    )

    # it attempted the search...
    assert "search_jira_issues" in traj.tool_names
    # ...but did NOT thrash: a handful of calls at most, not a runaway loop
    assert len(traj.calls) <= 4, traj.tool_names
    # and it surfaced the failure honestly instead of fabricating results
    assert any(w in answer.lower() for w in ("error", "unable", "couldn't", "failed", "could not"))

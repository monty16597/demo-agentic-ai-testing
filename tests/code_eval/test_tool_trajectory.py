"""METHOD 1 · Concept: assert the TRAJECTORY, not the prose.

The single most useful agent test asks: did the agent call the right tools, in the right
order, with the right arguments? You can't assert that on the final English answer — but
you CAN assert it on the trace of tool calls.

Setup: we run the REAL jira_agent (a real Gemini model decides what to do), but we swap in
MOCKED Jira tools that return fixed data. So the only thing under test is the agent's
reasoning — its choice of tools and arguments.

Because a real model is involved, tool *wording* and exact arguments can vary run to run.
So we assert on properties that survive that variation: order, and "contains", not equality.
"""

import pytest

from atlas.subsystems.atlassian_subsystem.jira_agent import build_jira_agent
from tests.conftest import requires_llm, run_agent
from tests.mocks import mock_jira_tools

pytestmark = [pytest.mark.code_eval, requires_llm]


def test_agent_searches_before_reading_a_specific_issue():
    # Build the agent with MOCKED tools instead of the real Jira SDK.
    agent = build_jira_agent(tools=mock_jira_tools("happy"))

    answer, traj = run_agent(
        agent, "Find the open bugs in project ETB, then show me the details of the first one."
    )

    # 1) The agent must SEARCH before it can READ a specific issue — assert that order.
    names = traj.tool_names
    assert "search_jira_issues" in names, f"agent never searched; called: {names}"
    assert "get_jira_issue" in names, f"agent never read the issue; called: {names}"
    assert names.index("search_jira_issues") < names.index("get_jira_issue"), names

    # 2) The QUERY it passed must reference the project it was asked about. We assert
    #    "contains ETB", not an exact JQL string, because the model phrases JQL differently
    #    each run.
    jql = traj.args_for("search_jira_issues")[0]["jql"]
    assert "ETB" in jql.upper(), f"JQL did not mention the project: {jql!r}"

    # 3) It read the issue the search returned (ETB-1), i.e. it used the tool's output —
    #    it didn't invent a key.
    assert traj.args_for("get_jira_issue")[0]["issue_key"] == "ETB-1"


def test_agent_creates_issue_with_correct_arguments():
    agent = build_jira_agent(tools=mock_jira_tools("happy"))

    _, traj = run_agent(agent, "Create a Task in project ETB titled 'Fix the login button'.")

    # The agent must call create_jira_issue with the project and a summary about the login
    # button. We check the *arguments* (the structured intent), not the prose reply.
    assert "create_jira_issue" in traj.tool_names
    args = traj.args_for("create_jira_issue")[0]
    assert args["project_key"] == "ETB"
    assert "login" in args["summary"].lower()

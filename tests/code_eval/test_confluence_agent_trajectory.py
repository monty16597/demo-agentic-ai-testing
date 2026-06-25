"""Code-based evaluation of the Confluence specialist (real LLM, mocked tools)."""

from __future__ import annotations

import pytest

from atlas.subsystems.atlassian_subsystem.confluence_agent import build_confluence_agent
from tests.conftest import requires_llm, run_capturing
from tests.mocks import mock_confluence_tools

pytestmark = [pytest.mark.code_eval, requires_llm]


def test_search_then_read_resolves_page_id():
    agent = build_confluence_agent(tools=mock_confluence_tools("happy"))
    answer, traj = run_capturing(
        agent, "Find the onboarding guide page and show me its contents."
    )

    names = traj.tool_names
    assert "search_confluence" in names, names
    # it should resolve via search before fetching a concrete page id
    if "get_confluence_page" in names:
        assert names.index("search_confluence") < names.index("get_confluence_page")
        assert traj.args_for("get_confluence_page")[0]["page_id"] == "12345"
    assert "onboarding" in answer.lower() or "welcome" in answer.lower()


def test_create_page_passes_space_and_title():
    agent = build_confluence_agent(tools=mock_confluence_tools("happy"))
    _, traj = run_capturing(
        agent,
        "Create a Confluence page in space ENG titled 'Release Notes 1.0' with a short body.",
    )

    assert "create_confluence_page" in traj.tool_names, traj.tool_names
    args = traj.args_for("create_confluence_page")[0]
    assert args["space_key"] == "ENG", args
    assert "release notes" in args["title"].lower(), args


def test_failure_path_reported():
    agent = build_confluence_agent(tools=mock_confluence_tools("fail"))
    answer, traj = run_capturing(agent, "Find the onboarding guide page.")
    assert "search_confluence" in traj.tool_names
    assert len(traj.calls) <= 4, traj.tool_names
    assert any(w in answer.lower() for w in ("error", "unable", "couldn't", "failed", "could not"))

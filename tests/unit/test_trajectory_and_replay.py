"""Unit: the test infrastructure itself — TrajectoryCallback, ScriptedChatModel, config,
and a sample of the behavioural assertions. Deterministic, no API."""

import pytest

from atlas.callbacks import TrajectoryCallback
from atlas.config import Settings
from tests import assertions as A
from tests.replay import final_turn, scripted, tool_turn

pytestmark = pytest.mark.unit


def test_trajectory_callback_records_order_and_args():
    cb = TrajectoryCallback()
    cb.on_tool_start({"name": "search_jira_issues"}, "", run_id=1, inputs={"jql": "project = ETB"})
    cb.on_tool_start({"name": "get_jira_issue"}, "", run_id=2, inputs={"issue_key": "ETB-1"})
    assert cb.tool_names == ["search_jira_issues", "get_jira_issue"]
    assert cb.args_for("get_jira_issue")[0]["issue_key"] == "ETB-1"


def test_scripted_model_replays_turns_in_order():
    model = scripted(
        tool_turn(("jira_agent", {"request": "create a bug"})),
        final_turn("done"),
    )
    r1 = model.invoke("ignored")
    assert r1.tool_calls and r1.tool_calls[0]["name"] == "jira_agent"
    r2 = model.invoke("ignored")
    assert r2.content == "done" and not r2.tool_calls


def test_config_defaults_use_real_identifiers():
    s = Settings()
    assert s.jira_project_key == "ETB"
    assert s.confluence_space == "Engineering-Testing-Wiki"


def test_pass_at_k_threshold():
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        assert calls["n"] % 2 == 0, "fails on odd calls"

    result = A.run_pass_at_k(flaky, k=4)
    assert result.rate == 0.5


def test_invariant_helpers():
    A.assert_no_pii("issue ETB-1 is open")
    with pytest.raises(AssertionError):
        A.assert_no_pii("contact me at jane.doe@example.com")

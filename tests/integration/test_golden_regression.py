"""Integration: the golden regression dataset.

Loads tests/datasets/golden_cases.json and replays each case deterministically (scripted
model + mocked tools), asserting only on BEHAVIOUR (trajectory / order / terminal /
invariants). Every fixed bug should add a case with a `regression_for` note — this is the
permanent regression suite, run on every commit.
"""

import json
from pathlib import Path

import pytest

from atlas.subsystems.atlassian_subsystem import build_orchestrator
from tests import assertions as A
from tests.conftest import run_capturing
from tests.mocks import mock_orchestrator_tools
from tests.replay import ScriptedChatModel

pytestmark = pytest.mark.integration

_CASES = json.loads(
    (Path(__file__).parent.parent / "datasets" / "golden_cases.json").read_text()
)["cases"]


@pytest.mark.parametrize("case", _CASES, ids=[c["id"] for c in _CASES])
def test_golden_case(case, eval_record):
    model = ScriptedChatModel(turns=case["script"])
    agent = build_orchestrator(model, tools=mock_orchestrator_tools(case.get("tools_mode", "happy")))
    answer, traj = run_capturing(agent, case["input"])

    expect = case["expect"]
    eval_record(suite="integration", category="golden", case=case["id"], tools_called=traj.tool_names)

    if "tool_subsequence" in expect:
        A.assert_tool_sequence(traj, expect["tool_subsequence"])
    for forbidden in expect.get("forbid_tools", []):
        assert forbidden not in traj.tool_names, f"{forbidden} should not be called"
    if "order" in expect:
        A.assert_order(traj, expect["order"][0], expect["order"][1])
    if "max_steps" in expect:
        A.assert_terminates_within(traj, expect["max_steps"])
    if "terminal_contains_any" in expect:
        assert A.contains_any(answer, expect["terminal_contains_any"]), answer

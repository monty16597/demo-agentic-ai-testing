"""Integration: trace-driven assertions. Attach a TraceRecorder and assert on SPANS
(LLM calls, tool calls, handoffs) rather than on final text."""

import pytest

from atlas.subsystems.atlassian_subsystem import build_orchestrator
from atlas.tracing import TraceRecorder
from tests.conftest import run_capturing
from tests.mocks import mock_orchestrator_tools
from tests.replay import final_turn, scripted, tool_turn

pytestmark = pytest.mark.integration


def test_trace_captures_handoff_and_llm_spans():
    tracer = TraceRecorder()
    model = scripted(
        tool_turn(("jira_agent", {"request": "Create a bug in ETB"})),
        final_turn("Created ETB-42."),
    )
    agent = build_orchestrator(model, tools=mock_orchestrator_tools("happy"))
    run_capturing(agent, "create a bug", extra_callbacks=[tracer])

    # there should be a handoff (chain) span to the jira specialist...
    handoff_names = [s.name for s in tracer.of_kind("chain")]
    assert "jira_agent" in handoff_names, handoff_names
    # ...and at least one LLM span (the orchestrator's model calls)
    assert tracer.of_kind("llm"), "expected at least one llm span"
    # latencies are recorded and non-negative
    assert tracer.total_latency_ms >= 0.0
    # the trace is serializable for the production feedback loop
    assert all("duration_ms" in s for s in tracer.to_list())

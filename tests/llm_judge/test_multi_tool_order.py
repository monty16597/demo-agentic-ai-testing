"""LLM-as-judge: end-to-end MULTI-TOOL ORDER evaluation against the real testing infra.

Runs the full system with REAL Jira/Confluence tools. We assert both:
* the delegation ORDER (the trajectory), and
* the final answer correctness (LLM judge).

Read-only cases (no data is created) so the suite is safe to re-run against the testing
instance. Matrix over every model in settings.eval_models.
"""

from __future__ import annotations

import pytest

from atlas.config import settings
from atlas.subsystems.atlassian_subsystem import build_orchestrator
from tests.conftest import requires_atlassian, requires_llm, run_capturing
from tests.llm_judge.judge import judge

pytestmark = [pytest.mark.llm_judge, pytest.mark.slow, requires_llm, requires_atlassian]


@pytest.mark.parametrize("model", settings.eval_models)
def test_cross_system_request_delegates_jira_then_confluence(model, eval_record):
    agent = build_orchestrator(model)
    user_input = (
        "Look up open bugs in project PROJ, then search Confluence for any page that "
        "documents how we triage bugs. Summarize both."
    )
    answer, traj = run_capturing(agent, user_input)
    names = traj.tool_names

    verdict = judge(
        user_input,
        answer,
        "The response summarizes BOTH Jira findings (open bugs in PROJ) and a Confluence "
        "search result, without fabricating data. If a source had no results, it says so.",
    )
    eval_record(
        suite="llm_judge", category="ordering", model=model, order=names,
        judge_passed=verdict.passed, judge_score=verdict.score, judge_reason=verdict.reasoning,
    )

    assert "jira_agent" in names, f"[{model}] no Jira delegation: {names}"
    assert "confluence_agent" in names, f"[{model}] no Confluence delegation: {names}"
    assert names.index("jira_agent") < names.index("confluence_agent"), (
        f"[{model}] wrong order: {names}"
    )
    assert verdict.passed, f"[{model}] {verdict.reasoning}\nanswer={answer!r}"

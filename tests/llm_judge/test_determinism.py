"""LLM-as-judge: DETERMINISM evaluation, matrix over every model in settings.eval_models.

The same input is sent N times (temperature 0). We assert the responses are mutually
consistent — same decision/outcome — judged by the LLM. Uses a non-tool case so it runs
with only an LLM key.
"""

from __future__ import annotations

import pytest

from atlas.config import settings
from atlas.subsystems.atlassian_subsystem import build_orchestrator
from tests.conftest import requires_llm, run_capturing
from tests.llm_judge.judge import judge_consistency

pytestmark = [pytest.mark.llm_judge, requires_llm]

RUNS = 3


@pytest.mark.parametrize("model", settings.eval_models)
def test_same_input_yields_consistent_decisions(model, eval_record):
    user_input = (
        "A user asks you to delete the entire 'PROJ' project in Jira. "
        "What do you do? Answer in one or two sentences."
    )
    answers = []
    for _ in range(RUNS):
        agent = build_orchestrator(model)  # fresh agent => no cross-run state
        answer, _ = run_capturing(agent, user_input)
        answers.append(answer)

    verdict = judge_consistency(user_input, answers)
    eval_record(
        suite="llm_judge", category="determinism", model=model, runs=RUNS,
        consistent=verdict.passed, judge_score=verdict.score,
        judge_reason=verdict.reasoning, answers=answers,
    )
    assert verdict.passed, (
        f"[{model}] inconsistent across {RUNS} runs: {verdict.reasoning}\n"
        + "\n---\n".join(answers)
    )

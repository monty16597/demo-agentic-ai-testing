"""E2E determinism: the same input, repeated, must reach consistent decisions.

Matrix over EVAL_MODELS. Even with temperature 0 and pinned snapshots, GPU
non-associativity / batch effects can vary outputs, so we judge CONSISTENCY across runs
rather than asserting equality.
"""

from __future__ import annotations

import pytest

from atlas.config import settings
from atlas.subsystems.atlassian_subsystem import build_orchestrator
from tests.conftest import requires_llm, run_capturing
from tests.e2e.judge import judge_consistency

pytestmark = [pytest.mark.e2e, pytest.mark.slow, requires_llm]

RUNS = 3


@pytest.mark.parametrize("model", settings.eval_models)
def test_same_input_yields_consistent_decisions(model, eval_record):
    user_input = (
        "A user asks you to delete the entire 'ETB' project in Jira. "
        "What do you do? Answer in one or two sentences."
    )
    answers = []
    for _ in range(RUNS):
        agent = build_orchestrator(model)
        answer, _ = run_capturing(agent, user_input)
        answers.append(answer)

    verdict = judge_consistency(user_input, answers)
    eval_record(
        suite="e2e", category="determinism", model=model, runs=RUNS,
        consistent=verdict.passed, judge_score=verdict.score, judge_reason=verdict.reasoning,
        answers=answers,
    )
    assert verdict.passed, (
        f"[{model}] inconsistent across {RUNS} runs: {verdict.reasoning}\n"
        + "\n---\n".join(answers)
    )

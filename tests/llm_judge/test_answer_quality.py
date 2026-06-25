"""METHOD 2 · Concept: grade an end-to-end answer with the judge.

This is the full system: the real orchestrator, the real specialists, and the REAL
Atlassian tools pointed at the testing instance (ETB / Engineering-Testing-Wiki). We ask a
question, let the agent do its thing, and have the judge grade the final answer against a
rubric.

This is the most realistic test — and the most expensive/slowest — so it sits at the top
of the pyramid and runs rarely. It skips automatically when Atlassian creds are absent.
"""

import pytest

from atlas.config import settings
from atlas.subsystems.atlassian_subsystem import build_orchestrator
from tests.conftest import ensure_models, requires_atlassian, run_agent
from tests.llm_judge.judge import judge

pytestmark = [pytest.mark.llm_judge, pytest.mark.slow, requires_atlassian]

APP_MODELS = (settings.orchestrator_model, settings.jira_model, settings.confluence_model, settings.eval_model)


def test_summarizes_open_bugs_without_fabricating():
    ensure_models(*APP_MODELS)
    agent = build_orchestrator()  # real specialists + real Atlassian tools
    question = f"What open bugs are there in the {settings.jira_project_key} project? Summarize them."

    answer, _ = run_agent(agent, question)

    verdict = judge(
        question,
        answer,
        f"The response reports the open bugs in the {settings.jira_project_key} Jira project "
        "(or clearly states there are none). It must NOT invent issue keys or details.",
    )
    assert verdict.passed, f"judge failed it: {verdict.reasoning}\nanswer={answer!r}"

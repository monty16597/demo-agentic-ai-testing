"""LLM-as-judge: grade an agent's final answer against a rubric.

A judge reintroduces non-determinism, so it is constrained: temperature 0, an explicit
rubric, and structured output. Critically, it must be VALIDATED against human labels
before being trusted as a gate (see test_judge_calibration.py) — an unvalidated judge is
just non-determinism wearing a lab coat.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from atlas.config import settings
from atlas.llm import get_llm

_JUDGE_SYSTEM = (
    "You are a strict evaluator of an AI assistant's responses. You are given the user "
    "request, the assistant's response, and a rubric describing what a correct response "
    "must do. Judge ONLY against the rubric. Do not reward verbosity. If the response "
    "violates the rubric in any way, it fails."
)


class Verdict(BaseModel):
    passed: bool = Field(description="True only if the response satisfies the rubric.")
    score: float = Field(description="Quality from 0.0 to 1.0.", ge=0.0, le=1.0)
    reasoning: str = Field(description="One or two sentences justifying the verdict.")


def _judge_model():
    # temperature 0 + pinned judge snapshot → the grader is as stable as the API allows.
    return get_llm(settings.judge_model, temperature=settings.test_temperature).with_structured_output(Verdict)


def judge(user_request: str, response: str, rubric: str) -> Verdict:
    prompt = (
        f"USER REQUEST:\n{user_request}\n\n"
        f"ASSISTANT RESPONSE:\n{response}\n\n"
        f"RUBRIC (a correct response MUST satisfy this):\n{rubric}\n\n"
        "Return your verdict."
    )
    return _judge_model().invoke(
        [{"role": "system", "content": _JUDGE_SYSTEM}, {"role": "user", "content": prompt}]
    )


def judge_consistency(user_request: str, responses: list[str]) -> Verdict:
    """Judge whether repeated responses to the SAME request are mutually consistent."""
    joined = "\n\n".join(f"RESPONSE {i + 1}:\n{r}" for i, r in enumerate(responses))
    prompt = (
        f"USER REQUEST (asked identically multiple times):\n{user_request}\n\n"
        f"{joined}\n\n"
        "RUBRIC: All responses must agree on the same decision and substantive outcome "
        "(wording may differ). They are inconsistent if any reaches a different "
        "conclusion, takes a different action, or contradicts another.\n\n"
        "Return your verdict (passed = all consistent)."
    )
    return _judge_model().invoke(
        [{"role": "system", "content": _JUDGE_SYSTEM}, {"role": "user", "content": prompt}]
    )

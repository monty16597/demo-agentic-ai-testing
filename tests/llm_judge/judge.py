"""METHOD 2 · The LLM judge.

When an agent answers in free-form prose, you can't assert string equality. Instead you
ask a SEPARATE model to grade the answer against a rubric and return a structured verdict.

Three rules keep the judge trustworthy:
  1. Use a capable model (so the grader isn't the weak link) at temperature 0.
  2. Give it an explicit rubric — what MUST a correct answer do?
  3. Make it return STRUCTURED output (pass/fail + score + reasoning), so the test reads a
     boolean, not prose.

(A judge is itself a model, so it's not perfectly reliable. In a real project you'd also
spot-check it against human labels before trusting it as a gate. We keep it simple here.)
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from atlas.config import settings
from atlas.llm import get_llm

_SYSTEM = (
    "You are a strict evaluator of an AI assistant's response. You are given the user "
    "request, the assistant's response, and a rubric. Judge ONLY against the rubric. "
    "If the response violates the rubric in any way, it fails. Do not reward verbosity."
)


class Verdict(BaseModel):
    passed: bool = Field(description="True only if the response satisfies the rubric.")
    score: float = Field(description="Quality from 0.0 to 1.0.", ge=0.0, le=1.0)
    reasoning: str = Field(description="One sentence explaining the verdict.")


def judge(user_request: str, response: str, rubric: str) -> Verdict:
    """Grade `response` to `user_request` against `rubric`. Returns a structured Verdict."""
    grader = get_llm(settings.judge_model, temperature=0.0).with_structured_output(Verdict)
    prompt = (
        f"USER REQUEST:\n{user_request}\n\n"
        f"ASSISTANT RESPONSE:\n{response}\n\n"
        f"RUBRIC (a correct response MUST satisfy this):\n{rubric}\n\n"
        "Return your verdict."
    )
    return grader.invoke([{"role": "system", "content": _SYSTEM}, {"role": "user", "content": prompt}])

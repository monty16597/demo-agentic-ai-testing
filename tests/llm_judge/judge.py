"""METHOD 2 · The LLM judge.

When an agent answers in free-form prose, you can't assert string equality. Instead you
ask a SEPARATE model to grade the answer against a rubric and return a structured verdict.

Three rules keep the judge trustworthy:
  1. Use a capable model (so the grader isn't the weak link) at temperature 0.
  2. Give it an explicit rubric — what MUST a correct answer do?
  3. Make it return STRUCTURED output (pass/fail + score + reasoning), so the test reads a
     boolean, not prose.

(A judge is itself a model, so it's not perfectly reliable — keep EVAL_MODEL a CAPABLE
model. A tiny model often returns JSON but ignores the schema (e.g. score 0-100 instead of
0-1), or invents facts; the field validator below tolerates the former, and the harness
records the rest as failed runs. That unreliability is itself visible in the report.)
"""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from atlas.config import settings
from atlas.llm import get_llm

_SYSTEM = (
    "You are a strict evaluator of an AI assistant's response. You are given the user "
    "request, the assistant's response, and a rubric. Judge ONLY against the rubric. "
    "If the response violates the rubric in any way, it fails. Do not reward verbosity."
)


class Verdict(BaseModel):
    passed: bool = Field(description="True only if the response satisfies the rubric.")
    # No hard bound: weak models return 0-100 or other scales. We normalise to 0..1 below
    # so a non-conforming number doesn't crash the run (only `passed` is used to gate).
    score: float = Field(default=0.0, description="Quality 0..1 (best effort).")
    reasoning: str = Field(default="", description="One sentence explaining the verdict.")

    @field_validator("score", mode="before")
    @classmethod
    def _normalise_score(cls, v):
        try:
            v = float(v)
        except (TypeError, ValueError):
            return 0.0
        if v > 1.0:  # a 0-100 / 0-10 scale from a model that ignored the instruction
            v = v / 100.0 if v > 10.0 else v / 10.0
        return max(0.0, min(1.0, v))


def judge(user_request: str, response: str, rubric: str) -> Verdict:
    """Grade `response` to `user_request` against `rubric`. Returns a structured Verdict."""
    grader = get_llm(settings.eval_model, temperature=0.0).with_structured_output(Verdict)
    prompt = (
        f"USER REQUEST:\n{user_request}\n\n"
        f"ASSISTANT RESPONSE:\n{response}\n\n"
        f"RUBRIC (a correct response MUST satisfy this):\n{rubric}\n\n"
        "Return your verdict."
    )
    return grader.invoke([{"role": "system", "content": _SYSTEM}, {"role": "user", "content": prompt}])

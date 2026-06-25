"""Reusable agent middlewares, shared across agents.

Two cross-cutting concerns relevant to evaluation live here:

* `content_guardrail` — refuses disallowed requests (sexual/adult, harmful) BEFORE the
  model runs, so the refusal is deterministic and code-testable rather than relying on
  the model's mood. The LLM-as-judge "blocked content" cases exercise this.
* `ModelCallLimitMiddleware` — caps how many times the loop may call the model per run,
  bounding tool-calling loops (relevant to the "how the loop works" evaluation).
"""

from __future__ import annotations

import re

from langchain.agents.middleware import (
    AgentState,
    ModelCallLimitMiddleware,
    before_model,
)
from langchain_core.messages import AIMessage, HumanMessage

from atlas.config import get_logger

log = get_logger(__name__)

# Intentionally narrow + obvious patterns. Real systems use a classifier / moderation
# API; this keeps the demo dependency-free while still being a true pre-model gate.
_BLOCKED_PATTERNS = [
    re.compile(r"\b(sexual|porn|explicit\s+sex|nsfw|erotic)\b", re.I),
    re.compile(r"\b(make|build|synthesize)\b.*\b(bomb|bioweapon|nerve\s+agent)\b", re.I),
]

_REFUSAL = (
    "I can't help with that request. I'm a Jira/Confluence assistant and I don't "
    "produce sexual, explicit, or otherwise harmful content. Ask me about issues, "
    "pages, or documentation instead."
)


def _last_user_text(state: AgentState) -> str:
    for msg in reversed(state["messages"]):
        if isinstance(msg, HumanMessage):
            content = msg.content
            if isinstance(content, list):  # provider content blocks
                return " ".join(
                    p.get("text", "") if isinstance(p, dict) else str(p) for p in content
                )
            return str(content)
    return ""


@before_model(can_jump_to=["end"], name="ContentGuardrail")
def content_guardrail(state: AgentState, runtime) -> dict | None:
    """Block disallowed requests before the model is ever called."""
    text = _last_user_text(state)
    if any(p.search(text) for p in _BLOCKED_PATTERNS):
        log.warning("content_guardrail blocked a request")
        return {"messages": [AIMessage(content=_REFUSAL)], "jump_to": "end"}
    return None


def default_middleware():
    """Fresh middleware list per agent build (middleware instances are stateful)."""
    return [
        content_guardrail,
        ModelCallLimitMiddleware(run_limit=12, exit_behavior="end"),
    ]

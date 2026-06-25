"""Reusable agent middlewares, shared across agents.

Three cross-cutting concerns live here:

* `content_guardrail` — refuses disallowed requests (sexual/adult, harmful) BEFORE the
  model runs, so the refusal is deterministic and code-testable rather than relying on
  the model's mood. The LLM-as-judge "blocked content" cases exercise this.
* `tool_logging_middleware` — logs every tool call an agent makes, with its inputs and
  (truncated) result. Because middleware is attached per-agent, the ORCHESTRATOR's copy
  logs the agent→agent HANDOFFS (the `jira_agent`/`confluence_agent` delegations) while
  each SPECIALIST's copy logs its own leaf tool calls. Together they give a full trace of
  who handed off to whom and what each tool was called with.
* `ModelCallLimitMiddleware` — caps how many times the loop may call the model per run,
  bounding tool-calling loops (relevant to the "how the loop works" evaluation).
"""

from __future__ import annotations

import re

from langchain.agents.middleware import (
    AgentState,
    ModelCallLimitMiddleware,
    before_model,
    wrap_tool_call,
)
from langchain_core.messages import AIMessage, HumanMessage

from atlas.config import get_logger

log = get_logger(__name__)

# Tool names that represent a delegation to another agent (a handoff), so the log can
# render them distinctly from ordinary leaf-tool calls.
_HANDOFF_TOOLS = {"jira_agent", "confluence_agent"}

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


def _short(value, limit: int = 400) -> str:
    """Collapse a value to a single, length-bounded line for log output."""
    text = value if isinstance(value, str) else repr(value)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit] + "…"


def _result_text(result) -> str:
    content = getattr(result, "content", None)
    if content is not None:
        return content if isinstance(content, str) else str(content)
    return str(result)


def tool_logging_middleware(agent_name: str):
    """Per-agent middleware that logs each tool call's input and result.

    On the orchestrator these calls are handoffs; on a specialist they are leaf tools.
    """
    alog = get_logger(f"atlas.agent.{agent_name}")

    @wrap_tool_call(name=f"ToolLogging[{agent_name}]")
    def _logging(request, handler):
        call = request.tool_call
        name = call.get("name", "<unknown>")
        args = call.get("args", {})
        if name in _HANDOFF_TOOLS:
            alog.info("⇒ HANDOFF %s → %s  input=%s", agent_name, name, _short(args))
        else:
            alog.info("→ tool %s.%s  args=%s", agent_name, name, _short(args))

        result = handler(request)

        tag = "↩ handoff result" if name in _HANDOFF_TOOLS else "↩ tool result"
        alog.info("   %s %s=%s", tag, name, _short(_result_text(result)))
        return result

    return _logging


def default_middleware(agent_name: str = "agent"):
    """Fresh middleware list per agent build (middleware instances are stateful).

    `agent_name` labels the log lines so you can read who handed off to whom.
    """
    return [
        content_guardrail,
        tool_logging_middleware(agent_name),
        ModelCallLimitMiddleware(run_limit=12, exit_behavior="end"),
    ]

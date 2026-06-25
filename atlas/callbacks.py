"""Reusable model-call callbacks (logging / token accounting / tracing).

`TrajectoryCallback` is the backbone of the *code-based* evaluation: it records, in
order, every tool the agent invoked and the exact arguments (the "query") it passed.
Tests assert against `.calls` to check the tool loop, flow, and arguments.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler

from atlas.config import get_logger

log = get_logger(__name__)


@dataclass
class ToolCall:
    name: str
    args: dict[str, Any]


@dataclass
class TrajectoryCallback(BaseCallbackHandler):
    """Captures the ordered sequence of tool calls + their inputs during one run."""

    calls: list[ToolCall] = field(default_factory=list)

    def on_tool_start(
        self,
        serialized: dict[str, Any],
        input_str: str,
        *,
        run_id: UUID,
        inputs: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        name = (serialized or {}).get("name") or kwargs.get("name") or "<unknown>"
        args = inputs if inputs is not None else {"input": input_str}
        self.calls.append(ToolCall(name=name, args=dict(args)))

    # --- convenience accessors used by assertions ----------------------------
    @property
    def tool_names(self) -> list[str]:
        return [c.name for c in self.calls]

    def args_for(self, tool_name: str) -> list[dict[str, Any]]:
        return [c.args for c in self.calls if c.name == tool_name]


class CostCallback(BaseCallbackHandler):
    """Minimal token/usage logger; attach when invoking the model."""

    def on_llm_end(self, response, **kwargs: Any) -> None:
        try:
            usage = response.llm_output.get("usage_metadata") if response.llm_output else None
            if usage:
                log.info("token usage: %s", usage)
        except Exception:  # pragma: no cover - logging must never break a run
            pass

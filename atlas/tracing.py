"""Structured, trace-driven instrumentation.

A `TraceRecorder` is a LangChain callback that captures one SPAN per LLM call, tool call,
and chain step — each with name, kind, latency, and attributes (tool args/result,
token usage). Tests then assert on SPANS within the trace (not on final text), and the
same spans can be exported to a backend for the production feedback loop.

This is intentionally dependency-free. To ship real distributed tracing, swap the body of
`_start`/`_end` for OpenTelemetry spans (`opentelemetry-sdk`) — the recorder's public
shape (`.spans`, `.to_list()`) and the assertion API stay identical, so tests don't change.
The payoff is the loop: distill real production traces (especially failures) into new
eval cases (see tests/datasets/golden_cases.json) so the suite tracks real usage.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler


@dataclass
class Span:
    name: str
    kind: str  # "llm" | "tool" | "chain"
    start: float
    end: float | None = None
    attributes: dict[str, Any] = field(default_factory=dict)

    @property
    def duration_ms(self) -> float:
        return ((self.end or self.start) - self.start) * 1000.0


class TraceRecorder(BaseCallbackHandler):
    """Records spans for LLM/tool/chain events. Attach as a callback when invoking."""

    def __init__(self) -> None:
        self.spans: list[Span] = []
        self._open: dict[UUID, Span] = {}

    # --- llm ---
    def on_llm_start(self, serialized, prompts, *, run_id, **kwargs):
        self._start(run_id, name=(serialized or {}).get("name", "llm"), kind="llm")

    def on_llm_end(self, response, *, run_id, **kwargs):
        attrs = {}
        try:
            for gens in getattr(response, "generations", []) or []:
                for gen in gens:
                    um = getattr(getattr(gen, "message", None), "usage_metadata", None)
                    if um:
                        attrs["usage"] = dict(um)
        except Exception:  # pragma: no cover
            pass
        self._end(run_id, attrs)

    # --- tool / handoff ---
    def on_tool_start(self, serialized, input_str, *, run_id, inputs=None, **kwargs):
        name = (serialized or {}).get("name", "tool")
        kind = "chain" if name in ("jira_agent", "confluence_agent") else "tool"
        self._start(run_id, name=name, kind=kind,
                    attributes={"args": inputs if inputs is not None else input_str})

    def on_tool_end(self, output, *, run_id, **kwargs):
        self._end(run_id, {"result": str(getattr(output, "content", output))[:500]})

    # --- helpers ---
    def _start(self, run_id, *, name, kind, attributes=None):
        span = Span(name=name, kind=kind, start=time.perf_counter(), attributes=attributes or {})
        self._open[run_id] = span
        self.spans.append(span)

    def _end(self, run_id, attrs):
        span = self._open.pop(run_id, None)
        if span is not None:
            span.end = time.perf_counter()
            span.attributes.update(attrs)

    # --- accessors used by trace-driven assertions ---
    def of_kind(self, kind: str) -> list[Span]:
        return [s for s in self.spans if s.kind == kind]

    @property
    def total_latency_ms(self) -> float:
        return sum(s.duration_ms for s in self.spans)

    def to_list(self) -> list[dict]:
        return [asdict(s) | {"duration_ms": s.duration_ms} for s in self.spans]

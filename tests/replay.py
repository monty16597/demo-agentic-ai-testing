"""Record-and-replay: a deterministic chat model driven by a script / cassette.

This is the workhorse of deterministic agent testing. Instead of calling a real LLM
(slow, costly, flaky), the agent loop is driven by a fixed sequence of model "turns" —
each turn is either tool calls (which the agent then executes against MOCKED tools) or a
final text answer. That makes orchestration logic — routing, handoffs, ordering, retries,
error handling — fully reproducible in CI with NO network and NO API key.

Turns are plain dicts so they can be authored inline or loaded from a JSON "cassette"
(the VCR pattern):

    {"content": "", "tool_calls": [{"name": "jira_agent", "args": {"request": "..."}}]}
    {"content": "All done."}

A cassette is recorded once from a real run, then replayed forever (until you
intentionally re-record), which is what pins the model side of the test.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import PrivateAttr

CASSETTE_DIR = Path(__file__).parent / "cassettes"


class ScriptedChatModel(BaseChatModel):
    """Replays a fixed list of turns, one per model invocation. Deterministic.

    Ignores the incoming messages (the script decides what the model "says"); supports
    `bind_tools` as a no-op so it can sit inside a tool-bound agent. When the script is
    exhausted it repeats the LAST turn (which should be a final, tool-call-free answer),
    so a misscripted test fails by hitting the model-call limit rather than hanging.
    """

    turns: list[dict[str, Any]]
    _idx: int = PrivateAttr(default=0)

    @property
    def _llm_type(self) -> str:
        return "scripted-replay"

    def bind_tools(self, tools, **kwargs):  # noqa: ANN001 - signature mirrors base
        return self

    def with_structured_output(self, schema, **kwargs):  # pragma: no cover - judge use
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        turn = self.turns[min(self._idx, len(self.turns) - 1)]
        self._idx += 1
        tool_calls = [
            {"name": tc["name"], "args": tc.get("args", {}), "id": f"call_{self._idx}_{i}"}
            for i, tc in enumerate(turn.get("tool_calls", []))
        ]
        message = AIMessage(content=turn.get("content", ""), tool_calls=tool_calls)
        return ChatResult(generations=[ChatGeneration(message=message)])


# --- authoring helpers -------------------------------------------------------
def tool_turn(*calls: tuple[str, dict]) -> dict:
    """A model turn that issues one or more tool calls: tool_turn(('jira_agent', {...}))."""
    return {"content": "", "tool_calls": [{"name": n, "args": a} for n, a in calls]}


def final_turn(content: str) -> dict:
    """A terminal model turn with a text answer and no tool calls."""
    return {"content": content}


def scripted(*turns: dict) -> ScriptedChatModel:
    """Build a scripted model from inline turns."""
    return ScriptedChatModel(turns=list(turns))


def from_cassette(name: str) -> ScriptedChatModel:
    """Load a scripted model from tests/cassettes/<name>.json."""
    path = CASSETTE_DIR / f"{name}.json"
    data = json.loads(path.read_text())
    return ScriptedChatModel(turns=data["turns"])


def record_cassette(name: str, turns: list[dict]) -> Path:
    """Persist turns as a cassette (used by a one-time record step, not in CI)."""
    CASSETTE_DIR.mkdir(exist_ok=True)
    path = CASSETTE_DIR / f"{name}.json"
    path.write_text(json.dumps({"turns": turns}, indent=2))
    return path

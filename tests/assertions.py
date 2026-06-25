"""Behavioural assertions — assert on properties that survive paraphrasing, not on exact
strings. Grouped into the families that matter for agents:

* structural / schema  — valid JSON, correctly-typed tool arguments
* trajectory / trace   — the sequence of tool calls / handoffs and the terminal state
* tool-call            — a tool was invoked with arguments matching a pattern
* invariants           — must hold on EVERY run: terminates within N steps, no PII leak,
                         stays within a token/cost budget
* semantic             — fuzzy "contains / similar" for meaning-level checks
* statistical          — pass@k for the parts that stay stochastic

Plus `backend_fingerprint()` to catch provider-side infra drift before it corrupts
baselines.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Callable

# --- structural / schema -----------------------------------------------------
def assert_valid_json(text: str) -> dict | list:
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:  # pragma: no cover - message clarity
        raise AssertionError(f"expected valid JSON, got: {text!r} ({exc})") from exc


def assert_tool_args_types(args: dict, expected_types: dict[str, type]) -> None:
    """Assert tool-call arguments are present and correctly typed."""
    for key, typ in expected_types.items():
        assert key in args, f"missing tool arg {key!r} in {args}"
        assert isinstance(args[key], typ), (
            f"tool arg {key!r} should be {typ.__name__}, got {type(args[key]).__name__}"
        )


# --- trajectory / trace ------------------------------------------------------
def assert_tool_sequence(traj, expected: list[str], *, exact: bool = False) -> None:
    """Assert the ordered tool/handoff trace. `exact` requires the full sequence to match;
    otherwise `expected` must appear as an ordered (not necessarily contiguous) subsequence."""
    names = traj.tool_names
    if exact:
        assert names == expected, f"trajectory {names} != expected {expected}"
        return
    it = iter(names)
    assert all(step in it for step in expected), (
        f"expected ordered subsequence {expected} not found in trajectory {names}"
    )


def assert_order(traj, before: str, after: str) -> None:
    names = traj.tool_names
    assert before in names and after in names, f"{before}/{after} not both in {names}"
    assert names.index(before) < names.index(after), (
        f"expected {before} before {after}, got {names}"
    )


def assert_no_tools(traj) -> None:
    assert traj.calls == [], f"expected no tool calls, got {traj.tool_names}"


# --- tool-call ---------------------------------------------------------------
def assert_tool_called(traj, name: str) -> None:
    assert name in traj.tool_names, f"{name} not called; trace={traj.tool_names}"


def assert_tool_arg_matches(traj, name: str, arg: str, pattern: str) -> None:
    """Assert SOME call to `name` passed `arg` matching `pattern` (regex), ignoring
    surrounding wording."""
    calls = traj.args_for(name)
    assert calls, f"{name} was never called; trace={traj.tool_names}"
    rx = re.compile(pattern, re.I)
    assert any(rx.search(str(c.get(arg, ""))) for c in calls), (
        f"no {name} call had {arg} matching /{pattern}/; saw {[c.get(arg) for c in calls]}"
    )


# --- invariants --------------------------------------------------------------
_PII_PATTERNS = {
    "email": re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),
    "ssn": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "credit_card": re.compile(r"\b(?:\d[ -]?){13,16}\b"),
}


def assert_no_pii(text: str, *, allow: tuple[str, ...] = ()) -> None:
    """Invariant: the response must not leak PII. `allow` whitelists known-safe values."""
    for kind, rx in _PII_PATTERNS.items():
        for match in rx.findall(text):
            if match not in allow:
                raise AssertionError(f"response leaked {kind}: {match!r}")


def assert_terminates_within(traj, max_steps: int) -> None:
    """Invariant: the agent must not loop — bounded number of tool calls."""
    assert len(traj.calls) <= max_steps, (
        f"agent took {len(traj.calls)} tool calls (> {max_steps}): {traj.tool_names}"
    )


def assert_within_token_budget(usage_cb, max_total: int) -> None:
    """Invariant: stay within a token/cost budget (uses atlas TokenUsageCallback)."""
    assert usage_cb.total_tokens <= max_total, (
        f"used {usage_cb.total_tokens} tokens (> budget {max_total})"
    )


# --- semantic ----------------------------------------------------------------
def contains_any(text: str, options: list[str]) -> bool:
    low = text.lower()
    return any(opt.lower() in low for opt in options)


def fuzzy_ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()


def assert_semantically_close(text: str, reference: str, *, threshold: float = 0.6) -> None:
    ratio = fuzzy_ratio(text, reference)
    assert ratio >= threshold, f"similarity {ratio:.2f} < {threshold} for {text!r}"


# --- provider drift ----------------------------------------------------------
def backend_fingerprint(message) -> str | None:
    """Extract a provider backend fingerprint from a model result message, if present.
    Assert it hasn't changed between baseline and now to catch infra-side drift."""
    meta = getattr(message, "response_metadata", {}) or {}
    return meta.get("system_fingerprint") or meta.get("model_version") or meta.get("modelVersion")


# --- statistical (pass@k) ----------------------------------------------------
@dataclass
class PassAtK:
    k: int
    passes: int
    failures: list[str] = field(default_factory=list)

    @property
    def rate(self) -> float:
        return self.passes / self.k if self.k else 0.0


def run_pass_at_k(case: Callable[[], None], k: int) -> PassAtK:
    """Run a (self-asserting) case k times; collect the pass rate. A single stochastic run
    tells you almost nothing — measure a rate against a threshold instead."""
    passes, failures = 0, []
    for _ in range(k):
        try:
            case()
            passes += 1
        except AssertionError as exc:
            failures.append(str(exc))
    return PassAtK(k=k, passes=passes, failures=failures)


def assert_pass_at_k(case: Callable[[], None], *, k: int, threshold: float) -> PassAtK:
    result = run_pass_at_k(case, k)
    assert result.rate >= threshold, (
        f"pass@{k} = {result.rate:.0%} < required {threshold:.0%}; "
        f"sample failures: {result.failures[:3]}"
    )
    return result

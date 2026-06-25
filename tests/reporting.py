"""Behaviour-determinism report.

Each behaviour scenario is run K times (K = "test instances", set by the user). The pass
rate across those K runs is the agent's BEHAVIOURAL DETERMINISM for that scenario:

  * K/K passed  -> consistent and correct   (deterministic)
  * 0/K passed  -> consistent and wrong     (deterministic, but a real failure)
  * mixed       -> NON-deterministic / flaky (sometimes right, sometimes not)

Tests record a result here via `record()`; `conftest.py` calls `write_report()` at the end
of the session to emit `reports/determinism-<model>.md` (+ a JSON sibling for tooling).
"""

from __future__ import annotations

import datetime as _dt
import json
import re
from dataclasses import dataclass
from pathlib import Path

from atlas.config import settings

REPORT_DIR = Path("reports")


def _profile() -> str:
    """A filesystem-safe label for the current run, derived from the orchestrator model,
    so each profile (.env.test-gemini / .env.test-ollama) writes its OWN report file
    instead of overwriting the previous one."""
    return re.sub(r"[^a-z0-9.]+", "-", settings.orchestrator_model.lower()).strip("-")


@dataclass
class _Row:
    scenario: str
    model: str
    passes: int
    k: int

    @property
    def rate(self) -> float:
        return self.passes / self.k if self.k else 0.0

    @property
    def deterministic(self) -> bool:
        # same outcome every time (all pass OR all fail) == deterministic behaviour
        return self.passes in (0, self.k)

    @property
    def verdict(self) -> str:
        if self.passes == self.k:
            return "✅ consistent (always passes)"
        if self.passes == 0:
            return "❌ consistent (always fails)"
        return "⚠️ NON-deterministic (flaky)"


# Collected over the test session (one process == one run, so no reset needed).
_rows: list[_Row] = []


def record(*, scenario: str, model: str | None, passes: int, k: int) -> None:
    _rows.append(_Row(scenario=scenario, model=model or "-", passes=passes, k=k))


def write_report() -> None:
    if not _rows:
        return
    REPORT_DIR.mkdir(exist_ok=True)
    k = max((r.k for r in _rows), default=0)
    flaky = [r for r in _rows if not r.deterministic]

    summary = _by_model()
    profile = _profile()

    lines = [
        f"# Behaviour Determinism Report — `{profile}`",
        "",
        f"_Generated {_dt.datetime.now():%Y-%m-%d %H:%M:%S}_  ·  **K = {k}** runs per scenario",
        "",
        "## Application under test",
        "",
        "| Role | Model |",
        "|---|---|",
        f"| orchestrator | `{settings.orchestrator_model}` |",
        f"| jira agent | `{settings.jira_model}` |",
        f"| confluence agent | `{settings.confluence_model}` |",
        f"| evaluation (judge) | `{settings.eval_model}` |",
        "",
        # Each model that drove scenarios, scored for how consistently it behaved.
        "## By model — overall consistency",
        "",
        "| Model | Scenarios | Consistent (deterministic) | Always-correct | Avg pass rate |",
        "|---|---|---|---|---|",
    ]
    for s in summary:
        lines.append(
            f"| {s['model']} | {s['scenarios']} | {s['consistent']}/{s['scenarios']} "
            f"({s['consistent_pct']:.0%}) | {s['correct']}/{s['scenarios']} | {s['avg_rate']:.0%} |"
        )

    lines += [
        "",
        "## Per scenario",
        "",
        "| Scenario | Model | Passed | Pass rate | Determinism |",
        "|---|---|---|---|---|",
    ]
    for r in sorted(_rows, key=lambda r: (r.scenario, r.model)):
        lines.append(f"| {r.scenario} | {r.model} | {r.passes}/{r.k} | {r.rate:.0%} | {r.verdict} |")
    lines += [
        "",
        f"**{len(_rows)} scenario runs · {len(flaky)} non-deterministic (flaky).**",
        "",
    ]
    (REPORT_DIR / f"determinism-{profile}.md").write_text("\n".join(lines))

    payload = {
        "profile": profile,
        "k": k,
        "application": {
            "orchestrator_model": settings.orchestrator_model,
            "jira_model": settings.jira_model,
            "confluence_model": settings.confluence_model,
            "eval_model": settings.eval_model,
        },
        "by_model": summary,
        "scenarios": [
            {"scenario": r.scenario, "model": r.model, "passes": r.passes, "k": r.k,
             "rate": r.rate, "deterministic": r.deterministic}
            for r in _rows
        ],
    }
    (REPORT_DIR / f"determinism-{profile}.json").write_text(json.dumps(payload, indent=2))


def _by_model() -> list[dict]:
    """Aggregate every scenario into one consistency score PER application model."""
    models: dict[str, list[_Row]] = {}
    for r in _rows:
        models.setdefault(r.model, []).append(r)

    out = []
    for model, rows in models.items():
        n = len(rows)
        consistent = sum(1 for r in rows if r.deterministic)     # same outcome every run
        correct = sum(1 for r in rows if r.passes == r.k)        # always passed
        avg_rate = sum(r.rate for r in rows) / n if n else 0.0
        out.append({
            "model": model,
            "scenarios": n,
            "consistent": consistent,
            "consistent_pct": consistent / n if n else 0.0,
            "correct": correct,
            "avg_rate": avg_rate,
        })
    # most consistent model first
    return sorted(out, key=lambda s: (-s["consistent_pct"], -s["avg_rate"], s["model"]))

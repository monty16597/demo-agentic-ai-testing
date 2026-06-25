"""Behaviour-determinism report.

Each behaviour scenario is run K times (K = "test instances", set by the user). The pass
rate across those K runs is the agent's BEHAVIOURAL DETERMINISM for that scenario:

  * K/K passed  -> consistent and correct   (deterministic)
  * 0/K passed  -> consistent and wrong     (deterministic, but a real failure)
  * mixed       -> NON-deterministic / flaky (sometimes right, sometimes not)

Tests record a result here via `record()`; `conftest.py` calls `write_report()` at the end
of the session to emit `reports/determinism.md` (+ a JSON sibling for tooling).
"""

from __future__ import annotations

import datetime as _dt
import json
from dataclasses import dataclass
from pathlib import Path

REPORT_DIR = Path("reports")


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

    lines = [
        "# Behaviour Determinism Report",
        "",
        f"_Generated {_dt.datetime.now():%Y-%m-%d %H:%M:%S}_  ·  **K = {k}** runs per scenario",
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
    (REPORT_DIR / "determinism.md").write_text("\n".join(lines))

    payload = [
        {"scenario": r.scenario, "model": r.model, "passes": r.passes, "k": r.k,
         "rate": r.rate, "deterministic": r.deterministic}
        for r in _rows
    ]
    (REPORT_DIR / "determinism.json").write_text(json.dumps(payload, indent=2))

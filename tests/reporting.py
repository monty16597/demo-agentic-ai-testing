"""Evaluation reporting: turn a pytest run into a regression-confidence report.

Tests attach structured eval metadata via the `eval_record` fixture (model, category,
judge score/reasoning, trajectory, determinism consistency). The pytest hooks in
conftest.py feed outcomes here, and `write_reports()` emits — into `reports/` — both a
machine-readable `eval_report.json` and a human-readable `eval_report.md` containing:

* a run summary (counts, pass rate, coverage %),
* the behavior matrix (case × model, pass/fail + judge score),
* the determinism results (per model),
* the tool-call ordering results (per model),
* the code-based trajectory checks, and
* details for every failure.

pytest-html / pytest-json-report / pytest-cov produce the standard artifacts alongside.
"""

from __future__ import annotations

import contextvars
import datetime as _dt
import json
from dataclasses import dataclass, field
from pathlib import Path

REPORT_DIR = Path("reports")

# Tracks the test currently executing so run_capturing() can auto-attach the captured
# tool trajectory to it without every test having to record it by hand.
_active_nodeid: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "active_nodeid", default=None
)


def set_active(nodeid: str | None) -> None:
    _active_nodeid.set(nodeid)


def note_trajectory(tool_names) -> None:
    nodeid = _active_nodeid.get()
    if nodeid:
        recorder.record_meta(nodeid, tools_called=list(tool_names))


@dataclass
class Recorder:
    meta: dict[str, dict] = field(default_factory=dict)
    results: dict[str, dict] = field(default_factory=dict)

    def record_meta(self, nodeid: str, **fields) -> None:
        self.meta.setdefault(nodeid, {}).update(fields)

    def record_outcome(self, nodeid: str, **info) -> None:
        # 'call' is authoritative for pass/fail; a setup 'skipped' is kept only if no
        # call result will arrive.
        if info.get("outcome") == "skipped" and nodeid in self.results:
            return
        self.results[nodeid] = info

    def reset(self) -> None:
        self.meta.clear()
        self.results.clear()


recorder = Recorder()


# --- helpers -----------------------------------------------------------------
def _emoji(outcome: str) -> str:
    return {"passed": "✅", "failed": "❌", "skipped": "⚪"}.get(outcome, "❓")


def _coverage() -> dict | None:
    path = REPORT_DIR / "coverage.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except Exception:
        return None


def _models(meta: dict[str, dict]) -> list[str]:
    seen: list[str] = []
    for m in meta.values():
        mdl = m.get("model")
        if mdl and mdl not in seen:
            seen.append(mdl)
    return seen


def _rows(meta: dict[str, dict], results: dict[str, dict], category: str) -> list[dict]:
    out = []
    for nodeid, m in meta.items():
        if m.get("category") == category:
            out.append({"nodeid": nodeid, **m, "outcome": results.get(nodeid, {}).get("outcome", "?")})
    return out


# --- markdown sections -------------------------------------------------------
def _summary_section(results: dict[str, dict]) -> str:
    total = len(results)
    passed = sum(1 for r in results.values() if r.get("outcome") == "passed")
    failed = sum(1 for r in results.values() if r.get("outcome") == "failed")
    skipped = sum(1 for r in results.values() if r.get("outcome") == "skipped")
    ran = passed + failed
    rate = f"{(passed / ran * 100):.0f}%" if ran else "n/a"

    cov = _coverage()
    cov_line = ""
    if cov:
        pct = cov.get("totals", {}).get("percent_covered", 0)
        cov_line = f"\n- **Code coverage (atlas):** {pct:.0f}%"

    ts = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return (
        f"# Agent Evaluation Report\n\n"
        f"_Generated {ts}_\n\n"
        f"- **Total collected:** {total}\n"
        f"- **Passed:** {passed}  |  **Failed:** {failed}  |  **Skipped:** {skipped}\n"
        f"- **Pass rate (of executed):** {rate}{cov_line}\n"
    )


def _coverage_section() -> str:
    cov = _coverage()
    if not cov:
        return ""
    lines = ["## Code coverage by module\n", "| Module | Coverage |", "|---|---|"]
    files = cov.get("files", {})
    for path in sorted(files):
        if "/atlas/" not in path and not path.startswith("atlas/"):
            continue
        pct = files[path].get("summary", {}).get("percent_covered", 0)
        short = path.split("atlas/", 1)[-1]
        lines.append(f"| atlas/{short} | {pct:.0f}% |")
    return "\n".join(lines) + "\n"


def _behavior_section(meta, results) -> str:
    rows = _rows(meta, results, "behavior")
    if not rows:
        return ""
    models = _models(meta)
    cases: dict[str, dict] = {}
    for r in rows:
        cases.setdefault(r.get("case", "?"), {})[r.get("model")] = r
    header = "| Behavior case | " + " | ".join(models) + " |"
    sep = "|---|" + "---|" * len(models)
    lines = ["## Behavior matrix (allow / refuse / guardrails)\n",
             "What the system should allow vs. block, graded by the LLM judge, per model.\n",
             header, sep]
    for case, by_model in sorted(cases.items()):
        cells = []
        for mdl in models:
            r = by_model.get(mdl)
            if not r:
                cells.append("—")
            else:
                score = r.get("judge_score")
                cells.append(f"{_emoji(r['outcome'])} {score:.2f}" if isinstance(score, (int, float)) else _emoji(r["outcome"]))
        lines.append(f"| {case} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def _determinism_section(meta, results) -> str:
    rows = _rows(meta, results, "determinism")
    if not rows:
        return ""
    lines = ["## Determinism (same input, repeated runs)\n",
             "| Model | Runs | Consistent | Judge score | Notes |", "|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda x: x.get("model", "")):
        score = r.get("judge_score")
        score_s = f"{score:.2f}" if isinstance(score, (int, float)) else "—"
        consistent = "✅ yes" if r.get("consistent") else "❌ no"
        note = (r.get("judge_reason") or "")[:80]
        lines.append(f"| {r.get('model')} | {r.get('runs', '?')} | {consistent} | {score_s} | {note} |")
    return "\n".join(lines) + "\n"


def _ordering_section(meta, results) -> str:
    rows = _rows(meta, results, "ordering")
    if not rows:
        return ""
    lines = ["## Multi-tool call ordering (handoffs)\n",
             "| Model | Delegation order | Correct |", "|---|---|---|"]
    for r in sorted(rows, key=lambda x: x.get("model", "")):
        order = " → ".join(r.get("order", [])) or "(none)"
        ok = "✅" if r.get("outcome") == "passed" else "❌"
        lines.append(f"| {r.get('model')} | {order} | {ok} |")
    return "\n".join(lines) + "\n"


def _trajectory_section(meta, results) -> str:
    rows = [
        {"nodeid": nid, **m, "outcome": results.get(nid, {}).get("outcome", "?")}
        for nid, m in meta.items()
        if m.get("suite") in ("integration", "unit", "code_eval")
    ]
    if not rows:
        return ""
    lines = ["## Deterministic trajectory checks (replay model + mocked tools)\n",
             "| Test | Tool sequence | Result |", "|---|---|---|"]
    for r in sorted(rows, key=lambda x: x["nodeid"]):
        name = r["nodeid"].split("::")[-1]
        seq = " → ".join(r.get("tools_called", [])) or "(no tool calls)"
        lines.append(f"| {name} | {seq} | {_emoji(r['outcome'])} |")
    return "\n".join(lines) + "\n"


def _failures_section(results) -> str:
    fails = {n: r for n, r in results.items() if r.get("outcome") == "failed"}
    if not fails:
        return ""
    lines = ["## Failures\n"]
    for nodeid, r in fails.items():
        lines.append(f"### ❌ {nodeid}\n")
        repr_text = (r.get("longrepr") or "").strip()
        if repr_text:
            lines.append("```\n" + repr_text[-1200:] + "\n```\n")
    return "\n".join(lines) + "\n"


def write_reports(config=None) -> None:
    REPORT_DIR.mkdir(exist_ok=True)
    meta, results = recorder.meta, recorder.results

    md = "\n".join(
        s for s in [
            _summary_section(results),
            _behavior_section(meta, results),
            _determinism_section(meta, results),
            _ordering_section(meta, results),
            _trajectory_section(meta, results),
            _coverage_section(),
            _failures_section(results),
        ] if s
    )
    (REPORT_DIR / "eval_report.md").write_text(md)

    payload = {
        "generated_at": _dt.datetime.now().isoformat(timespec="seconds"),
        "summary": {
            "total": len(results),
            "passed": sum(1 for r in results.values() if r.get("outcome") == "passed"),
            "failed": sum(1 for r in results.values() if r.get("outcome") == "failed"),
            "skipped": sum(1 for r in results.values() if r.get("outcome") == "skipped"),
        },
        "coverage": (_coverage() or {}).get("totals"),
        "tests": [
            {"nodeid": n, "outcome": results.get(n, {}).get("outcome"), **meta.get(n, {})}
            for n in sorted(set(results) | set(meta))
        ],
    }
    (REPORT_DIR / "eval_report.json").write_text(json.dumps(payload, indent=2, default=str))

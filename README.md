# demo-agentic-testing

A demo of **evaluation testing for an agentic application**. The app under test is a
small multi-agent Atlassian assistant — an **orchestrator** that delegates to a **Jira
agent** and a **Confluence agent** — and the point of the repo is the layered testing
strategy on top of it: the **testing pyramid, applied to agents**.

| Tier | Dir | What it tests | Model | Tools | Determinism | When |
|---|---|---|---|---|---|---|
| **Unit** | `tests/unit/` | the non-stochastic parts: output parsing, guardrail regex, tool implementations, the harness itself | none | none | fully deterministic | every commit |
| **Integration** | `tests/integration/` | orchestration logic: routing, **handoffs**, **ordering**, retries, failure handling, invariants | **replay** (scripted) | **mocked** | fully deterministic, no API | every commit |
| **E2E** | `tests/e2e/` | whole-system **behavior**: allow vs refuse, adult/harmful blocking, ordering, **determinism**, judged answers | **real** (matrix) | **real** (ETB / Engineering-Testing-Wiki) | stochastic → **pass@k** | nightly / pre-release |

Keep the deterministic tiers (unit + integration) **fat** and run them on every commit;
keep the stochastic tier (e2e) **thin** and run it nightly. The e2e tier runs as a
**matrix over `EVAL_MODELS`** so every case is checked per model.

## Core ideas

- **Control non-determinism at the source.** Temperature 0, a fixed seed where the API
  exposes one, and — critically — **pin exact model snapshots, not "latest" aliases** (a
  silent provider update is the #1 cause of a green suite going red). The harness freezes
  RNG + UUID generation; the model side is pinned by record/replay. See [config.py](atlas/config.py).
- **Record-and-replay is the workhorse.** A scripted model ([tests/replay.py](tests/replay.py))
  + VCR-style cassettes ([tests/cassettes/](tests/cassettes/)) drive the agent loop with
  zero API calls, so orchestration logic is deterministic, fast, and free.
- **Behavioural assertions, not exact-match.** Assert on properties that survive
  paraphrasing — schema, trajectory/trace, tool-call patterns, and invariants (terminates
  within N steps, no PII leak, within token budget). See [tests/assertions.py](tests/assertions.py).
- **Golden dataset + regression-from-bugs.** [tests/datasets/golden_cases.json](tests/datasets/golden_cases.json)
  is the permanent regression suite; **every fixed bug becomes a case** (with a
  `regression_for` note).
- **Statistical evaluation for what stays stochastic.** The e2e tier runs each case K
  times and asserts a **pass rate** (`pass@k`) against a threshold — a principled
  flakiness budget instead of one flaky red run.
- **A validated judge.** The LLM judge is constrained (temp 0, rubric, structured output)
  **and** checked against human labels ([test_judge_calibration.py](tests/e2e/test_judge_calibration.py))
  before being trusted as a gate — an unvalidated judge is just non-determinism in a lab coat.
- **Trace-driven.** [atlas/tracing.py](atlas/tracing.py) records spans (LLM/tool/handoff
  with latency + tokens); tests assert on spans, and the same spans feed the production
  loop (real failure traces → new golden cases).

## Architecture

```mermaid
flowchart TD
    user[User] --> cli["app/cli (interface)"]
    cli --> core["atlas/main.py · run()"]
    core --> orch["Orchestrator agent<br/>(atlassian_subsystem)"]

    orch -->|jira_agent tool| jira["Jira specialist"]
    orch -->|confluence_agent tool| conf["Confluence specialist"]

    jira --> jt["atlas/tools/jira<br/>(Atlassian SDK)"]
    conf --> ct["atlas/tools/confluence<br/>(Atlassian SDK)"]
    jt --> jira_api[(Jira Cloud)]
    ct --> conf_api[(Confluence Cloud)]

    subgraph core_services [core services]
        cfg[config + logging]
        llm["llm.py get_llm()"]
        db["db.py InMemorySaver"]
        mw["middlewares<br/>content guardrail + call limit"]
        cb["callbacks<br/>TrajectoryCallback / cost"]
    end
    orch -.uses.-> core_services
    jira -.uses.-> core_services
    conf -.uses.-> core_services

    subgraph eval [evaluation harness · tests/]
        ce["code_eval<br/>mock tools → assert trajectory"]
        lj["llm_judge<br/>real tools → LLM grades answer"]
    end
    ce -. mocks .-> jira
    ce -. mocks .-> conf
    ce -. mocks .-> orch
    lj --> orch
```

Dependency direction is strictly downward: `app → atlas (core) → subsystems → tools`.
Every agent — orchestrator and specialists alike — follows the same four-file contract
(`__init__.py`, `prompt.txt`, `tools.py`, `agent.py`).

## Project layout

```
main.py                      # thin root entry
app/cli/                     # interface: stdin/stdout ↔ core
atlas/                       # CORE package
├── config.py                # settings (.env) + app-wide logging
├── llm.py                   # get_llm() / resolve_model() — Google GenAI
├── db.py                    # InMemorySaver checkpointer (swap here for Postgres/Dynamo)
├── middlewares.py           # content guardrail + tool-logging + model-call limit
├── callbacks.py             # TrajectoryCallback, TokenUsageCallback, CostCallback
├── tracing.py               # TraceRecorder — spans (LLM/tool/handoff), OTel-ready
├── helpers.py               # pure utilities
├── main.py                  # builds orchestrator, exposes run()
├── subsystems/
│   └── atlassian_subsystem/ # ORCHESTRATOR (its tools are the two specialists)
│       ├── prompt.txt  tools.py  agent.py
│       ├── jira_agent/       # specialist  (prompt/tools/agent/__init__)
│       └── confluence_agent/ # specialist  (prompt/tools/agent/__init__)
└── tools/
    ├── jira/main.py          # leaf tools (atlassian SDK)
    └── confluence/main.py
tests/
├── conftest.py              # skip-gates, run_capturing(), freeze_world(), reporting hooks
├── mocks.py                 # mocked tools (happy/fail) + mocked specialists
├── replay.py                # ScriptedChatModel + VCR-style cassette loader
├── assertions.py            # behavioural assertions + invariants + pass@k
├── reporting.py             # eval report generator
├── cassettes/               # recorded model scripts (VCR)
├── datasets/golden_cases.json  # golden regression dataset (every bug → a case)
├── unit/                    # TIER 1 — deterministic, no API
├── integration/            # TIER 2 — replay model + mocked tools, deterministic
└── e2e/                     # TIER 3 — real models, statistical (pass@k); judge.py + calibration
```

## How the deterministic trajectory checks work

`atlas/callbacks.py::TrajectoryCallback` records every `on_tool_start` as an ordered
list of `(tool_name, args)`. Integration tests drive the agent with a **scripted replay
model** + **mocked tools**, then assert on the trace via [tests/assertions.py](tests/assertions.py):
`assert_tool_sequence`, `assert_order`, `assert_tool_arg_matches` (e.g. the Confluence
handoff carried `ETB-42`), plus invariants like `assert_terminates_within`. No API key,
fully reproducible.

## How the LLM-as-judge evaluation grades

`tests/e2e/judge.py` asks a stronger, **pinned** model (`JUDGE_MODEL`, temp 0) for a
structured `Verdict(passed, score, reasoning)` against a per-case rubric;
`judge_consistency()` grades determinism. The judge is itself validated against human
labels in [test_judge_calibration.py](tests/e2e/test_judge_calibration.py), and behaviour
cases are graded **pass@k** (run K times, require a pass-rate threshold).

## Runtime logging (agent-to-agent handoffs)

`atlas/middlewares.py::tool_logging_middleware` is attached to every agent, so the logs
show the full delegation trace: the orchestrator logs each **handoff** to a specialist
(with the request it passed and the answer returned), and each specialist logs its own
**leaf tool calls** (with arguments and truncated results). `atlas/main.py` logs the
user input and final answer. Example:

```
atlas.run             | ▶ [thread=cli model=default] user input: Create a bug in ETB and document it
atlas.agent.orchestrator | ⇒ HANDOFF orchestrator → jira_agent  input={'request': 'Create a bug ...'}
atlas.agent.jira_agent   | → tool jira_agent.create_jira_issue  args={'project_key': 'ETB', ...}
atlas.agent.jira_agent   |    ↩ tool result create_jira_issue={"key": "ETB-42", ...}
atlas.agent.orchestrator |    ↩ handoff result jira_agent=Done. Created ETB-42 ...
atlas.agent.orchestrator | ⇒ HANDOFF orchestrator → confluence_agent  input=...
atlas.run             | ■ [thread=cli] final answer: ...
```

Set verbosity with `LOG_LEVEL` (default `INFO`).

## Evaluation reports (regression confidence)

Every `pytest` run writes artifacts to `reports/` (gitignored):

| File | What |
|---|---|
| `reports/eval_report.md` | **the headline report** — run summary, **behavior matrix** (case × model, pass@k), **determinism**, **tool-call ordering**, deterministic **trajectory** checks, coverage, failures |
| `reports/eval_report.json` | the same data, machine-readable (for CI gates / trend tracking) |
| `reports/coverage.json` + `coverage_html/` | `atlas` code coverage |
| `reports/pytest.html` / `pytest.json` | standard pytest run reports |

Tests attach structured eval metadata (model, pass@k rate, judge score + reasoning,
trajectory, determinism verdict) via the `eval_record` fixture; `tests/reporting.py`
aggregates it. Because the e2e tier is a **matrix over `EVAL_MODELS`**, the tables are
per-model — so a regression on one model is visible at a glance.

## Configuration

All settings come from `.env` (see [`.env.example`](.env.example)): `GOOGLE_API_KEY`,
`DEFAULT_MODEL`, `EVAL_MODELS` (**pin exact snapshots**), `JUDGE_MODEL`, `TEST_TEMPERATURE`,
`MODEL_SEED`, the `JIRA_*` / `CONFLUENCE_*` creds, the testing identifiers
(`JIRA_PROJECT_KEY=ETB`, `JIRA_BOARD=Engineering-Testing-Board`,
`CONFLUENCE_SPACE=Engineering-Testing-Wiki`), and `LOG_LEVEL`. See [SETUP.md](SETUP.md).

## Quick start

```bash
uv sync
cp .env.example .env        # fill GOOGLE_API_KEY (+ Atlassian creds for the e2e tier)
uv run demo-agentic-testing "List open bugs in project ETB"

uv run pytest -m "unit or integration"   # deterministic, no API — every commit
uv run pytest -m e2e                      # real models, pass@k matrix — nightly
```

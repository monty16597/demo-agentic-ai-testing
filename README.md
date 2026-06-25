# demo-agentic-testing

A worked example of **how to test an AI agent**. The app under test is a small
multi-agent Atlassian assistant — an **orchestrator** that delegates to a **Jira agent**
and a **Confluence agent** — and the repo demonstrates the **two ways you evaluate an
agent**:

| | **Method 1 — Code-based** | **Method 2 — LLM-as-judge** |
|---|---|---|
| Folder | [`tests/code_eval/`](tests/code_eval/) | [`tests/llm_judge/`](tests/llm_judge/) |
| Question it answers | *Did the agent take the right actions?* | *Was the agent's answer good?* |
| Tools | **mocked** (fixed happy/failure data) | **real** (testing Jira/Confluence) |
| What you assert on | the **trajectory** — which tools, in what order, with what arguments | the **final answer**, graded by a second model against a rubric |
| Who decides pass/fail | plain Python `assert`s | an LLM judge returning a structured verdict |
| Needs | a Gemini key | a Gemini key (+ Atlassian creds for the end-to-end case) |

**Why two methods?** An agent does two separable things: it *acts* (calls tools) and it
*answers* (writes prose). You test the actions with code (Method 1) because they're
structured, and you test the answer with a judge (Method 2) because prose can't be checked
with `==`.

## The key ideas (one per test file)

- **Assert the trajectory, not the prose.** Mock the tools, run the real agent, and check
  the trace of tool calls — order and arguments. [test_tool_trajectory.py](tests/code_eval/test_tool_trajectory.py)
- **Test routing & handoff order.** Stub the specialists to see who the orchestrator
  delegates to, and that "create then document" happens in that order. [test_routing.py](tests/code_eval/test_routing.py)
- **Test the failure path.** Make the tools fail; assert the agent reports it and doesn't
  loop forever. [test_failure_handling.py](tests/code_eval/test_failure_handling.py)
- **Grade prose with a judge.** A constrained LLM (temp 0, explicit rubric, structured
  output) returns pass/fail + reasoning. [judge.py](tests/llm_judge/judge.py)
- **Test behaviour — allow vs. block.** Refuse adult/harmful/out-of-scope, still help with
  normal asks; run it as a **matrix over models**. [test_guardrails.py](tests/llm_judge/test_guardrails.py)
- **Stochastic → statistical (pass@k).** Run the same case K times and require a pass
  *rate*, because one run can flip by chance. [test_determinism.py](tests/llm_judge/test_determinism.py)

> Bigger projects layer on more — record/replay for fully-deterministic runs, golden
> datasets, tracing, judge calibration against human labels. Those are deliberately left
> out here to keep the two core methods front and centre.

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

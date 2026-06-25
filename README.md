# demo-agentic-testing

A demo of **evaluation testing for an agentic application**. The app under test is a
small multi-agent Atlassian assistant — an **orchestrator** that delegates to a **Jira
agent** and a **Confluence agent** — and the point of the repo is the two evaluation
strategies layered on top of it:

| Evaluation | What it tests | Tools | Judge | Needs |
|---|---|---|---|---|
| **Code-based** (`tests/code_eval/`) | each agent's **trajectory**: which tools it calls, in what **order**, and the **arguments/query** it passes; failure handling; loop bounds | **mocked** (fixed happy / failure responses) | Python assertions | LLM key |
| **LLM-as-judge** (`tests/llm_judge/`) | **end-to-end behavior**: what to allow vs refuse, adult/harmful content blocking, multi-tool ordering, **determinism** across repeated runs | **real** (testing Jira/Confluence) | an LLM grader (structured verdict) | LLM key (+ Atlassian creds for tool runs) |

Both styles run as a **matrix over multiple models** (`EVAL_MODELS`, default
`gemini-3-flash-lite` and `gemini-2.5-flash-lite`) so every behavior/determinism case is
checked on each model.

## Why two evaluations

- **Code-based eval** mocks the tools so responses are fixed and the network is never
  touched. That makes the *agent's reasoning* the only variable, so we can assert
  precisely on the **loop / flow / tool arguments** — and that failures are reported
  rather than retried forever.
- **LLM-as-judge eval** runs the *whole system* against a real (testing) environment and
  grades the final answer against a rubric. This is where behavior/guardrail/ordering/
  determinism are validated, model-by-model.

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
├── middlewares.py           # content guardrail + model-call limit
├── callbacks.py             # TrajectoryCallback (eval backbone), CostCallback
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
├── conftest.py              # skip-gates, run_capturing(), fake model
├── mocks.py                 # mocked tools (happy/fail) for code-based eval
├── code_eval/               # trajectory assertions (real LLM, mocked tools)
└── llm_judge/               # judge.py + behavior/order/determinism (model matrix)
```

## How the code-based evaluation captures trajectories

`atlas/callbacks.py::TrajectoryCallback` records every `on_tool_start` as an ordered
list of `(tool_name, args)`. Tests build an agent with **mocked tools** and assert on
`.tool_names` (order) and `.args_for("tool")` (the query passed). Example assertions:
"searched before reading", "JQL contained the named project", "created issue with the
right `project_key`", "reported the failure without looping".

## How the LLM-as-judge evaluation grades

`tests/llm_judge/judge.py` asks a stronger model (`JUDGE_MODEL`) for a structured
`Verdict(passed, score, reasoning)` against a per-case rubric. `judge_consistency()`
grades whether repeated answers to the same input agree (determinism).

## Runtime logging (agent-to-agent handoffs)

`atlas/middlewares.py::tool_logging_middleware` is attached to every agent, so the logs
show the full delegation trace: the orchestrator logs each **handoff** to a specialist
(with the request it passed and the answer returned), and each specialist logs its own
**leaf tool calls** (with arguments and truncated results). `atlas/main.py` logs the
user input and final answer. Example:

```
atlas.run             | ▶ [thread=cli model=default] user input: Create a bug in PROJ and document it
atlas.agent.orchestrator | ⇒ HANDOFF orchestrator → jira_agent  input={'request': 'Create a bug ...'}
atlas.agent.jira_agent   | → tool jira_agent.create_jira_issue  args={'project_key': 'PROJ', ...}
atlas.agent.jira_agent   |    ↩ tool result create_jira_issue={"key": "PROJ-42", ...}
atlas.agent.orchestrator |    ↩ handoff result jira_agent=Done. Created PROJ-42 ...
atlas.agent.orchestrator | ⇒ HANDOFF orchestrator → confluence_agent  input=...
atlas.run             | ■ [thread=cli] final answer: ...
```

Set verbosity with `LOG_LEVEL` (default `INFO`).

## Evaluation reports (regression confidence)

Every `pytest` run writes artifacts to `reports/` (gitignored):

| File | What |
|---|---|
| `reports/eval_report.md` | **the headline report** — run summary, **behavior matrix** (case × model), **determinism** results, **tool-call ordering**, code-based **trajectory** checks, coverage, and failure details |
| `reports/eval_report.json` | the same data, machine-readable (for CI gates / trend tracking) |
| `reports/coverage.json` + `coverage_html/` | `atlas` code coverage |
| `reports/pytest.html` / `pytest.json` | standard pytest run reports |

Tests attach structured eval metadata (model, judge score + reasoning, trajectory,
determinism verdict) via the `eval_record` fixture; `tests/reporting.py` aggregates it.
Because the LLM-judge suite is a **matrix over `EVAL_MODELS`**, the behavior/determinism/
ordering tables are per-model — so a regression on one model is visible at a glance.

## Configuration

All settings come from `.env` (see [`.env.example`](.env.example)): `GOOGLE_API_KEY`,
`DEFAULT_MODEL`, `EVAL_MODELS`, `JUDGE_MODEL`, the `JIRA_*` / `CONFLUENCE_*` creds, and
`LOG_LEVEL`. See [SETUP.md](SETUP.md) to install and run.

## Quick start

```bash
uv sync
cp .env.example .env        # then fill in GOOGLE_API_KEY (+ Atlassian creds for e2e)
uv run demo-agentic-testing "List open bugs in project PROJ"

uv run pytest -m code_eval  # trajectory evals (mocked tools)
uv run pytest -m llm_judge  # behavior + determinism (matrix over EVAL_MODELS)
```

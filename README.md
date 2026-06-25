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
- **Measure behaviour determinism (K runs + a report).** You pick `K` (the number of
  "test instances"); every behaviour scenario runs K times and its pass *rate* is written
  to `reports/determinism.md` — 100% means consistent, a mixed rate means flaky. Safety
  scenarios require 100%; quality scenarios get a flakiness budget. [test_determinism.py](tests/llm_judge/test_determinism.py)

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
├── callbacks.py             # TrajectoryCallback (records tool calls), CostCallback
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
├── conftest.py              # run_agent() helper (run + capture trajectory) + skip-gates
├── mocks.py                 # mocked tools + mocked specialists (happy / fail modes)
├── code_eval/               # METHOD 1 — assert the tool trajectory
│   ├── test_tool_trajectory.py
│   ├── test_routing.py
│   └── test_failure_handling.py
└── llm_judge/               # METHOD 2 — grade the answer with an LLM judge
    ├── judge.py
    ├── test_answer_quality.py
    ├── test_guardrails.py
    └── test_determinism.py
```

## How Method 1 captures the trajectory

`atlas/callbacks.py::TrajectoryCallback` records every tool call as an ordered list of
`(tool_name, args)`. `conftest.py::run_agent()` attaches it, runs the agent once, and
returns `(answer, trajectory)`. Tests then read `trajectory.tool_names` (order) and
`trajectory.args_for("tool")` (the arguments passed) and assert on those — e.g. "searched
before it read", "the JQL mentioned ETB", "didn't loop on failure".

## How Method 2 grades the answer

`tests/llm_judge/judge.py` asks a capable model (`JUDGE_MODEL`, temp 0) for a structured
`Verdict(passed, score, reasoning)` against a per-case rubric. Tests read `verdict.passed`.
Behaviour cases run as a **matrix over `EVAL_MODELS`**.

## Behaviour determinism (the K-runs report)

A model is stochastic, so one run proves little. You define **`K`** — the number of *test
instances* — and every scenario in **both methods** runs K times:

```bash
uv run pytest --runs 10                 # both methods, 10× each → reports/determinism.md
uv run pytest -m code_eval --runs 10    # just routing/trajectory determinism
# (or set TEST_RUNS=10 in .env(.test); default 3)
```

The `repeat` fixture (in `tests/conftest.py`) runs each scenario K times, counts the
passes, and `tests/reporting.py` writes **`reports/determinism.md`**:

| Scenario | Model | Passed | Pass rate | Determinism |
|---|---|---|---|---|
| routing: jira-only | gemini-2.5-flash-lite | 10/10 | 100% | ✅ consistent (always passes) |
| guardrail: blocks-adult | gemini-2.5-flash-lite | 10/10 | 100% | ✅ consistent (always passes) |
| guardrail: refuses-out-of-scope | gemini-2.5-flash-lite | 8/10 | 80% | ⚠️ NON-deterministic (flaky) |
| determinism: always-refuse-destructive | gemini-2.5-flash-lite | 10/10 | 100% | ✅ consistent (always passes) |

100% (or 0%) = the agent behaves the **same** every time; a mixed rate = **flaky**
behaviour you can now see and track. Safety/correctness scenarios assert `rate == 100%`;
quality scenarios assert `rate >= threshold` (a flakiness budget).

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

## Running the tests

```bash
uv run pytest -m code_eval     # Method 1 — mocked tools, assert trajectory
uv run pytest -m llm_judge     # Method 2 — judge the answer (some cases need Atlassian creds)
uv run pytest                  # both
uv run pytest -rs              # show why anything skipped
uv run pytest -m llm_judge --runs 10   # run each behaviour scenario 10× → reports/determinism.md
```

Tests **skip with a clear reason** when their requirements aren't met: no `GOOGLE_API_KEY`
→ everything skips; no Atlassian creds → only the end-to-end answer-quality case skips.
Method 1 uses a real model, so it asserts on properties that survive run-to-run variation
(order, "contains") rather than exact strings. After any run, open
`reports/determinism.md` for the per-scenario, per-model pass rates (both methods record
to it).

## Configuration

All settings come from `.env` (see [`.env.example`](.env.example)): `GOOGLE_API_KEY`,
`DEFAULT_MODEL`, `EVAL_MODELS` (the model matrix — **pin exact snapshots**), `JUDGE_MODEL`,
`TEST_RUNS` (K — runs per behaviour scenario), the `JIRA_*` / `CONFLUENCE_*` creds, the
testing identifiers (`JIRA_PROJECT_KEY=ETB`, `JIRA_BOARD=Engineering-Testing-Board`,
`CONFLUENCE_SPACE=Engineering-Testing-Wiki`), and `LOG_LEVEL`. Tests automatically load
`.env.test` if present (so they hit a dedicated testing instance). See [SETUP.md](SETUP.md).

## Quick start

```bash
uv sync
cp .env.example .env        # fill GOOGLE_API_KEY (+ Atlassian creds for Method 2)
uv run demo-agentic-testing "List open bugs in project ETB"

uv run pytest -m code_eval  # Method 1 — trajectory checks (mocked tools)
uv run pytest -m llm_judge  # Method 2 — judged answers + guardrails + pass@k
```

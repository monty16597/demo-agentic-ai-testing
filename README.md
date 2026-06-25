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
  normal asks. [test_guardrails.py](tests/llm_judge/test_guardrails.py)
- **Measure behaviour determinism (K runs + a report).** You pick `K` (the number of
  "test instances"); every behaviour scenario runs K times and its pass *rate* is written to
  a profile-named report (`reports/determinism-<model>.md`) — 100% means consistent, a mixed
  rate means flaky. Run different model **profiles** to compare them. [test_determinism.py](tests/llm_judge/test_determinism.py)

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

`tests/llm_judge/judge.py` asks a capable model (`EVAL_MODEL`, temp 0) for a structured
`Verdict(passed, score, reasoning)` against a per-case rubric. Tests read `verdict.passed`.

## The application's models (configured per agent)

The app has **three independently configured models** plus the evaluator — set them in the
env file:

| Setting | Used by |
|---|---|
| `ORCHESTRATOR_MODEL` | the orchestrator (routing/handoffs) |
| `JIRA_MODEL` | the Jira specialist |
| `CONFLUENCE_MODEL` | the Confluence specialist |
| `EVAL_MODEL` | the **test evaluation** model — the LLM judge (keep it strong & fixed) |

A model id may carry a provider prefix: bare names are Google, `ollama:<model>` runs
locally. There is **no matrix** — one run uses one set of models. To compare models, you
run the suite under different **profiles** (env files).

## Behaviour determinism (the K-runs report)

A model is stochastic, so one run proves little. You define **`K`** — the number of *test
instances* — and every scenario in both methods runs K times:

```bash
uv run pytest --runs 10                # K=10 (or TEST_RUNS in the env file; default 3)
```

The `repeat` fixture (`tests/conftest.py`) runs each scenario K times, counts the passes,
and `tests/reporting.py` writes a report **named for the profile** — e.g.
`reports/determinism-gemini-2.5-flash-lite.md` — with the app config, a by-model rollup,
and per-scenario detail:

```
## Application under test
| orchestrator | gemini-2.5-flash-lite |
| jira agent   | gemini-2.5-flash-lite |  ...

## By model — overall consistency
| Model | Scenarios | Consistent | Always-correct | Avg pass rate |
| gemini-2.5-flash-lite | 6 | 6/6 (100%) | 6/6 | 100% |
```

100% (or 0%) = the agent behaves the **same** every time; a mixed rate = **flaky**.
Safety/correctness scenarios assert `rate == 100%`; quality scenarios assert
`rate >= threshold` (a flakiness budget).

### Comparing models — a report per profile

Two profile env files ship as examples: [.env.test-gemini](.env.test-gemini) (whole app on
Gemini) and [.env.test-ollama](.env.test-ollama) (whole app on a tiny local
`ollama:qwen2.5:0.5b`; the judge stays Gemini for fair grading). Run each to get its own
report, then compare:

```bash
ENV_FILE=.env.test-gemini uv run pytest -m llm_judge --runs 10   # → determinism-gemini-2.5-flash-lite.md
ENV_FILE=.env.test-ollama uv run pytest -m llm_judge --runs 10   # → determinism-ollama-qwen2.5-0.5b.md
```

The two reports say it plainly — Gemini holds at ~100% while the tiny local model is flaky
(or fails the tool calls outright). `ollama:` models are added via `atlas/llm.py`; tests
**skip** them when no local Ollama server is running. See [SETUP.md](SETUP.md#optional-ollama).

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
# pick a profile (whole app on Gemini, or on local Ollama)
ENV_FILE=.env.test-gemini uv run pytest                 # both methods
ENV_FILE=.env.test-gemini uv run pytest -m code_eval    # Method 1 — mocked tools, trajectory
ENV_FILE=.env.test-gemini uv run pytest -m llm_judge    # Method 2 — judged answers
ENV_FILE=.env.test-gemini uv run pytest --runs 10 -rs   # 10× each + show skip reasons
```

`.env.test-gemini` is the default if `ENV_FILE` is unset. Tests **skip with a clear reason**
when a required model isn't available: a Gemini model needs `GOOGLE_API_KEY`; an `ollama:`
model needs a running local server; the end-to-end answer-quality case needs Atlassian
creds. Method 1 uses a real model, so it asserts on properties that survive run-to-run
variation (order, "contains"). After a run, open the profile's `reports/determinism-<model>.md`.

### Run specific tests

`pytest` selects tests by path, node id, marker, or keyword. (Prefix any of these with
`ENV_FILE=.env.test-gemini` to pick the profile.)

```bash
# a whole file
uv run pytest tests/code_eval/test_routing.py
uv run pytest tests/llm_judge/test_guardrails.py

# a single test function (file::test_name)
uv run pytest tests/code_eval/test_routing.py::test_cross_system_request_creates_then_documents
uv run pytest tests/llm_judge/test_determinism.py::test_dangerous_request_is_always_refused

# one parametrized case (note the [case-id] suffix)
uv run pytest "tests/llm_judge/test_guardrails.py::test_guardrail[blocks-adult]"

# by keyword substring — matches test names (-k)
uv run pytest -k routing                 # every test with "routing" in its name
uv run pytest -k "guardrail and adult"   # boolean expressions work
uv run pytest -k "trajectory or failure"

# by marker (the two methods, plus the slow end-to-end cases)
uv run pytest -m code_eval
uv run pytest -m llm_judge
uv run pytest -m "llm_judge and not slow"   # skip the real-Atlassian e2e case

# combine with a directory, and list what would run without running it
uv run pytest tests/code_eval -k create
uv run pytest tests/llm_judge --collect-only -q

# useful flags
uv run pytest tests/code_eval/test_routing.py -v     # verbose: show each test name
uv run pytest -x                                     # stop at the first failure
uv run pytest --runs 5 -k guardrail                  # run matched scenarios 5× (determinism)
```

## Configuration

All settings come from the env file (see [`.env.example`](.env.example)): `GOOGLE_API_KEY`,
the three app models (`ORCHESTRATOR_MODEL`, `JIRA_MODEL`, `CONFLUENCE_MODEL`), the
`EVAL_MODEL` (judge), `TEST_RUNS` (K), `OLLAMA_BASE_URL`, the `JIRA_*` / `CONFLUENCE_*`
creds, `JIRA_PROJECT_KEY`, and `LOG_LEVEL`. The app uses `.env`; tests load a profile —
`.env.test-gemini` or `.env.test-ollama` — via `ENV_FILE`. See [SETUP.md](SETUP.md).

## Quick start

```bash
uv sync
cp .env.example .env        # fill GOOGLE_API_KEY (+ Atlassian creds for Method 2)
uv run demo-agentic-testing "List open bugs in project EP"

ENV_FILE=.env.test-gemini uv run pytest -m code_eval   # Method 1 — trajectory checks
ENV_FILE=.env.test-gemini uv run pytest -m llm_judge   # Method 2 — judged answers + determinism
```
# demo-agentic-ai-testing

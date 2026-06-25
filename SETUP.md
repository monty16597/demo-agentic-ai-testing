# Setup

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (Astral) — owns the interpreter, venv, and lockfile.
- Python 3.12 (uv installs it from `.python-version` automatically).
- A Google GenAI / Gemini API key.
- (Optional, for end-to-end tool runs) an Atlassian **testing** site with Jira +
  Confluence and an API token.

## Install

```bash
uv sync          # creates .venv from uv.lock and installs the atlas package
```

Dependencies are managed with uv — add with `uv add <pkg>` / `uv add --group dev <pkg>`,
never by hand-editing `pyproject.toml`. Commit `uv.lock`.

## Configure

```bash
cp .env.example .env
```

Then edit `.env`:

| Variable | Required for | Notes |
|---|---|---|
| `GOOGLE_API_KEY` | any Gemini model + the judge | Gemini API key |
| `ORCHESTRATOR_MODEL` | the orchestrator | e.g. `gemini-2.5-flash-lite` or `ollama:qwen2.5:0.5b` |
| `JIRA_MODEL` | the Jira specialist | configured independently |
| `CONFLUENCE_MODEL` | the Confluence specialist | configured independently |
| `EVAL_MODEL` | the LLM-as-judge (test evaluation) | keep strong & fixed, e.g. `gemini-2.5-flash` |
| `TEST_RUNS` | K — runs per behaviour scenario | default `3`; override with `pytest --runs N` |
| `OLLAMA_BASE_URL` | `ollama:` models | default `http://localhost:11434` |
| `JIRA_*` / `CONFLUENCE_*` | the end-to-end answer-quality test | use a **testing** site |
| `JIRA_PROJECT_KEY` | which Jira project the e2e test targets | e.g. `ETB` |
| `LOG_LEVEL` | logging | `INFO` by default |

Atlassian API tokens: <https://id.atlassian.com/manage-profile/security/api-tokens>.

### Test profiles (`.env.test-gemini` / `.env.test-ollama`)

Tests run under a **profile** — an env file that sets the app's models. Two ship as
examples: `.env.test-gemini` (whole app on Gemini) and `.env.test-ollama` (whole app on a
tiny local Ollama model; the judge stays Gemini). Pick one with `ENV_FILE`:

```bash
ENV_FILE=.env.test-gemini uv run pytest      # default if ENV_FILE is unset
ENV_FILE=.env.test-ollama uv run pytest
```

Each profile writes its own report (`reports/determinism-<model>.md`), so you can compare
models. All `.env*` files are gitignored except `.env.example`. The app itself uses `.env`.

> No database to migrate: the demo uses an in-memory checkpointer (`atlas/db.py`). To
> make agent state durable, swap that one file for a Postgres/DynamoDB saver — see the
> scaffolding skill; nothing else changes.

## Run the app

```bash
# one-shot
uv run demo-agentic-testing "Create a bug in EP titled 'Login button broken'"

# interactive REPL
uv run demo-agentic-testing
```

## Run the tests

Two methods (`-m code_eval` / `-m llm_judge`), run under a profile via `ENV_FILE`
(defaults to `.env.test-gemini`):

```bash
# METHOD 1 — mock the tools, assert the agent's tool trajectory.
ENV_FILE=.env.test-gemini uv run pytest -m code_eval

# METHOD 2 — run the system, grade the answer with the LLM judge (EVAL_MODEL).
# The end-to-end "answer quality" case also needs the Atlassian creds above.
ENV_FILE=.env.test-gemini uv run pytest -m llm_judge

# both, and show skip reasons
ENV_FILE=.env.test-gemini uv run pytest -rs

# one file / one test
ENV_FILE=.env.test-gemini uv run pytest tests/code_eval/test_tool_trajectory.py
ENV_FILE=.env.test-gemini uv run pytest tests/llm_judge/test_guardrails.py -k blocks-adult

# BEHAVIOUR DETERMINISM: run each scenario K times -> reports/determinism-<model>.md
ENV_FILE=.env.test-gemini uv run pytest --runs 10
cat reports/determinism-gemini-2.5-flash-lite.md
```

Notes:
- Tests **skip with a clear reason** when a required model isn't available: a Gemini model
  needs `GOOGLE_API_KEY`; an `ollama:` model needs the local server up; the end-to-end
  answer-quality case needs Atlassian creds.
- One run = one set of models (no matrix). The three app models (`ORCHESTRATOR_MODEL`,
  `JIRA_MODEL`, `CONFLUENCE_MODEL`) are configured independently; **pin exact snapshots**,
  not rolling aliases (a silent provider update is the usual cause of a green suite going red).
- Method 1 uses a real model, so it can occasionally vary; its assertions check order and
  "contains", not exact strings.

## Optional: Ollama

To *show* that determinism depends on model quality, run the `.env.test-ollama` profile
(whole app on a tiny local model) and compare its report to the Gemini one. A model id
prefixed `ollama:` is routed to a local [Ollama](https://ollama.com) server.

```bash
# 1. install Ollama (https://ollama.com/download), then pull a small tool-capable model
ollama pull qwen2.5:0.5b        # ~400 MB; nominally supports tool calling, but flaky

# 2. run each profile (the ollama one keeps the Gemini judge, so GOOGLE_API_KEY is still needed)
ENV_FILE=.env.test-gemini uv run pytest -m llm_judge --runs 10
ENV_FILE=.env.test-ollama uv run pytest -m llm_judge --runs 10

# 3. compare the two reports
cat reports/determinism-gemini-2.5-flash-lite.md
cat reports/determinism-ollama-qwen2.5-0.5b.md
```

The Gemini report holds at ~100% while the tiny model is flaky (or fails tool calls
outright). If the Ollama server isn't running, those tests **skip** (with a "start it /
`ollama pull`" hint) instead of erroring. Add other providers (OpenAI, Anthropic, …) the
same way in `atlas/llm.py`.

## Lint

```bash
uv run ruff check .
```

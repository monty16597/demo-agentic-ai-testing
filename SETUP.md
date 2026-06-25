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
| `GOOGLE_API_KEY` | everything LLM-backed | Gemini API key |
| `DEFAULT_MODEL` | runtime app | default `gemini-2.5-flash-lite` |
| `EVAL_MODELS` | the Method 2 matrix | JSON array of **pinned snapshots**, e.g. `["gemini-2.5-flash-lite","gemini-2.5-flash"]` |
| `JUDGE_MODEL` | Method 2 judge grading | default `gemini-2.5-flash` (pin it too) |
| `TEST_RUNS` | K — runs per behaviour scenario (determinism) | default `3`; override per-run with `pytest --runs N` |
| `JIRA_URL` / `JIRA_EMAIL` / `JIRA_API_TOKEN` | end-to-end Jira tool runs | use a **testing** site |
| `CONFLUENCE_URL` / `CONFLUENCE_EMAIL` / `CONFLUENCE_API_TOKEN` | end-to-end Confluence tool runs | use a **testing** site |
| `JIRA_PROJECT_KEY` / `JIRA_BOARD` | which Jira project/board the agent/tests target | e.g. `ETB` / `Engineering-Testing-Board` |
| `CONFLUENCE_SPACE` / `CONFLUENCE_PAGE` | which Confluence space/page | e.g. `Engineering-Testing-Wiki` |
| `LOG_LEVEL` | logging | `INFO` by default |

Atlassian API tokens: <https://id.atlassian.com/manage-profile/security/api-tokens>.

### Separate config for tests (`.env.test`)

Keep your working data safe by giving the test suite its own instance identifiers:

```bash
cp .env .env.test     # then edit the board/space/page lines to the TESTING targets
```

The pytest suite loads `.env.test` automatically when it exists (via `tests/__init__.py`),
so `.env` keeps driving the app while e2e tests hit `ETB` / `Engineering-Testing-Board` /
`Engineering-Testing-Wiki`. Both files are gitignored (`.env.example` is the tracked
template). Run the app itself against the testing instance with
`ENV_FILE=.env.test uv run demo-agentic-testing "..."`.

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

Two methods, two markers:

```bash
# METHOD 1 — mock the tools, assert the agent's tool trajectory. Needs GOOGLE_API_KEY.
uv run pytest -m code_eval

# METHOD 2 — run the system, grade the answer with an LLM judge. Needs GOOGLE_API_KEY;
# the end-to-end "answer quality" case also needs the Atlassian creds above.
uv run pytest -m llm_judge

# both, and show skip reasons
uv run pytest
uv run pytest -rs

# one file / one test
uv run pytest tests/code_eval/test_tool_trajectory.py
uv run pytest tests/llm_judge/test_guardrails.py -k blocks-adult

# BEHAVIOUR DETERMINISM: run each scenario (both methods) K times -> reports/determinism.md
uv run pytest --runs 10                    # K=10 (else TEST_RUNS in .env, else 3)
cat reports/determinism.md
```

Notes:
- Tests **skip with a clear reason** when their env isn't set — no `GOOGLE_API_KEY` skips
  everything; no Atlassian creds skips only the end-to-end answer-quality case.
- `EVAL_MODELS` is the model **matrix** for Method 2's guardrail/determinism cases — list
  one id for a quick run, two+ to check every case on each model. **Pin exact snapshots**,
  not rolling aliases (a silent provider update is the usual cause of a green suite going red).
- Method 1 uses a real model, so it can occasionally vary; its assertions check order and
  "contains", not exact strings.

## Lint

```bash
uv run ruff check .
```

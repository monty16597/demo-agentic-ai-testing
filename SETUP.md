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
| `EVAL_MODELS` | the eval matrix | JSON array, e.g. `["gemini-3-flash-lite","gemini-2.5-flash-lite"]` |
| `JUDGE_MODEL` | llm_judge grading | default `gemini-2.5-flash` |
| `JIRA_URL` / `JIRA_EMAIL` / `JIRA_API_TOKEN` | end-to-end Jira tool runs | use a **testing** site |
| `CONFLUENCE_URL` / `CONFLUENCE_EMAIL` / `CONFLUENCE_API_TOKEN` | end-to-end Confluence tool runs | use a **testing** site |
| `LOG_LEVEL` | logging | `INFO` by default |

Atlassian API tokens: <https://id.atlassian.com/manage-profile/security/api-tokens>.

> No database to migrate: the demo uses an in-memory checkpointer (`atlas/db.py`). To
> make agent state durable, swap that one file for a Postgres/DynamoDB saver — see the
> scaffolding skill; nothing else changes.

## Run the app

```bash
# one-shot
uv run demo-agentic-testing "Create a bug in PROJ titled 'Login button broken'"

# interactive REPL
uv run demo-agentic-testing
```

## Run the evaluations

The suite is the testing pyramid. The bottom two tiers are deterministic and need NO API
key or network; the top tier hits real models.

```bash
# TIER 1+2 — deterministic, no API, no network. Run on every commit.
uv run pytest -m "unit or integration"

# just one tier
uv run pytest -m unit
uv run pytest -m integration

# TIER 3 — real models, statistical (pass@k), matrix over EVAL_MODELS. Needs GOOGLE_API_KEY.
# Run nightly / pre-release.
uv run pytest -m e2e

# e2e cases that execute REAL Jira/Confluence tools also need the Atlassian creds above;
# they are marked slow and skip automatically when creds are absent:
uv run pytest -m "e2e and slow"

# Everything (tests without the required env are skipped with a clear reason):
uv run pytest -rs
```

> Pin `EVAL_MODELS` to exact model snapshots, not rolling aliases — a silent provider
> update is the most common cause of a green suite suddenly going red.

## Evaluation reports

Every `pytest` run (configured via `addopts` in `pyproject.toml`) writes to `reports/`:

```
reports/eval_report.md     # headline: summary, behavior matrix, determinism,
                           #           tool-call ordering, trajectories, coverage, failures
reports/eval_report.json   # same data, machine-readable (CI gates / trends)
reports/coverage.json      # atlas code coverage (+ coverage_html/)
reports/pytest.html        # standard pytest HTML report (+ pytest.json)
```

Open the headline report after a run:

```bash
uv run pytest -m "unit or integration"   # deterministic — populates trajectory + coverage
open reports/eval_report.md               # or: cat reports/eval_report.md
open reports/pytest.html
```

The behavior / determinism / ordering tables populate from the **e2e** tier (need
`GOOGLE_API_KEY`; the ordering case also needs Atlassian creds). The unit + integration
tiers alone still produce a full report: trajectory checks, golden-case results, and
coverage — with no key.

Reporting plugins are dev dependencies (`pytest-cov`, `pytest-html`, `pytest-json-report`)
and are installed by `uv sync`.

Tests are skip-gated: with no `GOOGLE_API_KEY` only the offline guardrail tests run; the
rest report `SKIPPED` with the reason. `EVAL_MODELS` must contain valid model ids or the
matrix cases will error against the provider.

## Lint

```bash
uv run ruff check .
```

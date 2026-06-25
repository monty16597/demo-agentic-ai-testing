"""Jira leaf tools — wrap the Atlassian SDK. The docstrings ARE the tool descriptions.

These hit a real Jira (your testing instance) using credentials from `.env`. In the
code-based evaluation they are swapped for mocks so no network is touched; in the
LLM-as-judge evaluation they run for real against the testing project.
"""

from __future__ import annotations

import json
from functools import lru_cache

from langchain.tools import tool

from atlas.config import get_logger, settings

log = get_logger(__name__)


@lru_cache
def _client():
    from atlassian import Jira

    return Jira(
        url=settings.jira_url,
        username=settings.jira_email,
        password=settings.jira_api_token,
        cloud=True,
    )


def _err(action: str, exc: Exception) -> str:
    log.warning("jira %s failed: %s", action, exc)
    return f"ERROR: jira {action} failed: {exc}"


@tool
def search_jira_issues(jql: str, limit: int = 20) -> str:
    """Search Jira issues with a JQL query. Returns matching issue keys and summaries."""
    try:
        res = _client().jql(jql, limit=limit)
        issues = [
            {"key": i["key"], "summary": i["fields"]["summary"], "status": i["fields"]["status"]["name"]}
            for i in res.get("issues", [])
        ]
        return json.dumps({"total": res.get("total", len(issues)), "issues": issues})
    except Exception as exc:  # noqa: BLE001
        return _err("search", exc)


@tool
def get_jira_issue(issue_key: str) -> str:
    """Fetch a single Jira issue by key (e.g. 'PROJ-123'): summary, status, description, assignee."""
    try:
        i = _client().issue(issue_key)
        f = i["fields"]
        return json.dumps(
            {
                "key": i["key"],
                "summary": f["summary"],
                "status": f["status"]["name"],
                "assignee": (f.get("assignee") or {}).get("displayName"),
                "description": f.get("description"),
            }
        )
    except Exception as exc:  # noqa: BLE001
        return _err("get_issue", exc)


@tool
def create_jira_issue(
    project_key: str, summary: str, description: str = "", issue_type: str = "Task"
) -> str:
    """Create a new Jira issue in a project. Returns the new issue key."""
    try:
        created = _client().create_issue(
            fields={
                "project": {"key": project_key},
                "summary": summary,
                "description": description,
                "issuetype": {"name": issue_type},
            }
        )
        return json.dumps({"key": created["key"], "created": True})
    except Exception as exc:  # noqa: BLE001
        return _err("create_issue", exc)


@tool
def add_jira_comment(issue_key: str, comment: str) -> str:
    """Add a comment to an existing Jira issue."""
    try:
        _client().issue_add_comment(issue_key, comment)
        return json.dumps({"issue": issue_key, "commented": True})
    except Exception as exc:  # noqa: BLE001
        return _err("add_comment", exc)


@tool
def transition_jira_issue(issue_key: str, status_name: str) -> str:
    """Move a Jira issue to a new status/workflow state (e.g. 'In Progress', 'Done')."""
    try:
        _client().set_issue_status(issue_key, status_name)
        return json.dumps({"issue": issue_key, "status": status_name, "transitioned": True})
    except Exception as exc:  # noqa: BLE001
        return _err("transition", exc)

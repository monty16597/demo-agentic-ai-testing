"""Unit: leaf-tool implementations — error wrapping is deterministic (no network).

We monkeypatch the SDK client so the tool body runs without touching Atlassian, and
assert the tool returns a well-formed "ERROR:" string on failure (the contract the
agents and the failure-path tests rely on)."""

import json

import pytest

from atlas.tools.confluence import main as confluence_tools
from atlas.tools.jira import main as jira_tools

pytestmark = pytest.mark.unit


class _Boom:
    def __getattr__(self, _name):
        raise RuntimeError("connection refused")


def test_jira_search_wraps_errors(monkeypatch):
    monkeypatch.setattr(jira_tools, "_client", lambda: _Boom())
    out = jira_tools.search_jira_issues.invoke({"jql": "project = ETB"})
    assert out.startswith("ERROR: jira search failed")


def test_jira_create_wraps_errors(monkeypatch):
    monkeypatch.setattr(jira_tools, "_client", lambda: _Boom())
    out = jira_tools.create_jira_issue.invoke(
        {"project_key": "ETB", "summary": "x"}
    )
    assert out.startswith("ERROR: jira create_issue failed")


def test_confluence_search_wraps_errors(monkeypatch):
    monkeypatch.setattr(confluence_tools, "_client", lambda: _Boom())
    out = confluence_tools.search_confluence.invoke({"text": "onboarding"})
    assert out.startswith("ERROR: confluence search failed")


def test_jira_search_success_shape(monkeypatch):
    class _Client:
        def jql(self, jql, limit):
            return {"total": 1, "issues": [
                {"key": "ETB-1", "fields": {"summary": "s", "status": {"name": "Open"}}}
            ]}

    monkeypatch.setattr(jira_tools, "_client", lambda: _Client())
    out = jira_tools.search_jira_issues.invoke({"jql": "project = ETB"})
    data = json.loads(out)
    assert data["issues"][0]["key"] == "ETB-1"

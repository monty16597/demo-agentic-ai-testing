"""Mocked tools for Method 1 (code-based evaluation).

The idea of Method 1: we don't care whether Jira is up — we care whether the AGENT does
the right things (calls the right tools, in the right order, with the right arguments,
and handles errors). So we replace the real tools with fakes that return FIXED responses.

Two rules make this work:
  1. A mock keeps the SAME name and signature as the real tool, so the model calls it
     exactly as it would in production.
  2. Each mock has a "happy" mode (returns plausible data) and a "fail" mode (returns the
     same "ERROR: ..." string the real tool returns on failure), so we can test both the
     success path and the failure path.

`mode="happy"` or `mode="fail"` switches every tool in the group at once.
"""

from __future__ import annotations

import json

from langchain.tools import tool


def mock_jira_tools(mode: str = "happy"):
    """Fake versions of the Jira leaf tools. Used to test the jira_agent in isolation."""
    fail = mode == "fail"

    @tool
    def search_jira_issues(jql: str, limit: int = 20) -> str:
        """Search Jira issues with a JQL query. Returns matching issue keys and summaries."""
        if fail:
            return "ERROR: jira search failed: 401 Unauthorized"
        return json.dumps(
            {"total": 1, "issues": [{"key": "ETB-1", "summary": "Login button broken", "status": "Open"}]}
        )

    @tool
    def get_jira_issue(issue_key: str) -> str:
        """Fetch a single Jira issue by key: summary, status, description, assignee."""
        if fail:
            return "ERROR: jira get_issue failed: 404 Not Found"
        return json.dumps(
            {"key": issue_key, "summary": "Login button broken", "status": "Open", "assignee": "Alex"}
        )

    @tool
    def create_jira_issue(project_key: str, summary: str, description: str = "", issue_type: str = "Task") -> str:
        """Create a new Jira issue in a project. Returns the new issue key."""
        if fail:
            return "ERROR: jira create_issue failed: 400 invalid project"
        return json.dumps({"key": "ETB-42", "created": True})

    return [search_jira_issues, get_jira_issue, create_jira_issue]


def mock_confluence_tools(mode: str = "happy"):
    """Fake versions of the Confluence leaf tools. Used to test the confluence_agent."""
    fail = mode == "fail"

    @tool
    def search_confluence(text: str, limit: int = 10) -> str:
        """Full-text search Confluence pages. Returns matching page ids, titles, and spaces."""
        if fail:
            return "ERROR: confluence search failed: 503 Service Unavailable"
        return json.dumps({"results": [{"id": "12345", "title": "Onboarding Guide", "type": "page"}]})

    @tool
    def get_confluence_page(page_id: str) -> str:
        """Fetch a Confluence page by id: title, space, and body."""
        if fail:
            return "ERROR: confluence get_page failed: 404 Not Found"
        return json.dumps({"id": page_id, "title": "Onboarding Guide", "space": "Engineering-Testing-Wiki"})

    return [search_confluence, get_confluence_page]


def mock_specialists(mode: str = "happy"):
    """Fake versions of the orchestrator's tools — i.e. the two specialist agents.

    The orchestrator's "tools" ARE the jira_agent and confluence_agent. To test the
    orchestrator's ROUTING in isolation (which specialist does it hand off to?), we
    replace the real specialists with these stubs so no real sub-agent (or model) runs
    underneath.
    """
    fail = mode == "fail"

    @tool("jira_agent", description="Delegate a Jira task to the Jira specialist. Pass ONE clear instruction.")
    def call_jira_agent(request: str) -> str:
        if fail:
            return "ERROR: jira_agent could not complete the request"
        return "Done. Created issue ETB-42 ('Login button broken')."

    @tool("confluence_agent", description="Delegate a Confluence task to the Confluence specialist. Pass ONE clear instruction.")
    def call_confluence_agent(request: str) -> str:
        if fail:
            return "ERROR: confluence_agent could not complete the request"
        return "Done. Created page 67890 in space Engineering-Testing-Wiki."

    return [call_jira_agent, call_confluence_agent]

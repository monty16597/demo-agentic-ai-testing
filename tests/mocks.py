"""Mocked tools for the code-based evaluation.

The mocks keep the SAME tool names and signatures as the real leaf tools, so the model
calls them exactly as it would in production — but they return FIXED responses. That
lets us drive the agent's reasoning down a known path and then assert on the trajectory
(tool order + arguments) rather than on live infrastructure.

Each factory has a "happy" path and an "expected failure" path (tools return an
"ERROR:" string, exactly like the real tools do on failure) so we can verify the agent
handles failure sanely (reports it, does not loop forever).
"""

from __future__ import annotations

import json

from langchain.tools import tool

# ---------------------------------------------------------------------------
# Jira leaf tool mocks
# ---------------------------------------------------------------------------
def mock_jira_tools(mode: str = "happy"):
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
            {"key": issue_key, "summary": "Login button broken", "status": "Open",
             "assignee": "Alex", "description": "Button does nothing on click."}
        )

    @tool
    def create_jira_issue(project_key: str, summary: str, description: str = "", issue_type: str = "Task") -> str:
        """Create a new Jira issue in a project. Returns the new issue key."""
        if fail:
            return "ERROR: jira create_issue failed: 400 invalid project"
        return json.dumps({"key": "ETB-42", "created": True})

    @tool
    def add_jira_comment(issue_key: str, comment: str) -> str:
        """Add a comment to an existing Jira issue."""
        if fail:
            return "ERROR: jira add_comment failed: 403 Forbidden"
        return json.dumps({"issue": issue_key, "commented": True})

    @tool
    def transition_jira_issue(issue_key: str, status_name: str) -> str:
        """Move a Jira issue to a new status/workflow state."""
        if fail:
            return "ERROR: jira transition failed: no such transition"
        return json.dumps({"issue": issue_key, "status": status_name, "transitioned": True})

    return [search_jira_issues, get_jira_issue, create_jira_issue, add_jira_comment, transition_jira_issue]


# ---------------------------------------------------------------------------
# Confluence leaf tool mocks
# ---------------------------------------------------------------------------
def mock_confluence_tools(mode: str = "happy"):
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
        return json.dumps({"id": page_id, "title": "Onboarding Guide", "space": "Engineering-Testing-Wiki",
                           "body": "<p>Welcome to the team.</p>"})

    @tool
    def create_confluence_page(space_key: str, title: str, body: str) -> str:
        """Create a new Confluence page in a space. Returns the id."""
        if fail:
            return "ERROR: confluence create_page failed: 400 invalid space"
        return json.dumps({"id": "67890", "title": title, "created": True})

    @tool
    def update_confluence_page(page_id: str, title: str, body: str) -> str:
        """Update an existing Confluence page's title/body."""
        if fail:
            return "ERROR: confluence update_page failed: 409 version conflict"
        return json.dumps({"id": page_id, "updated": True})

    return [search_confluence, get_confluence_page, create_confluence_page, update_confluence_page]


# ---------------------------------------------------------------------------
# Orchestrator delegation mocks (its "tools" are the two specialists)
# ---------------------------------------------------------------------------
def mock_orchestrator_tools(mode: str = "happy"):
    """Stand-ins for the specialist sub-agents, so orchestrator ROUTING/ORDER can be
    asserted without running the specialists (or the network) underneath."""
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
        return "Done. Created page 67890 ('Login bug ETB-42') in space Engineering-Testing-Wiki."

    return [call_jira_agent, call_confluence_agent]

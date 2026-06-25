"""Jira specialist's tools = leaf tools from atlas/tools/jira."""

from atlas.tools.jira.main import (
    add_jira_comment,
    create_jira_issue,
    get_jira_issue,
    search_jira_issues,
    transition_jira_issue,
)

TOOLS = [
    search_jira_issues,
    get_jira_issue,
    create_jira_issue,
    add_jira_comment,
    transition_jira_issue,
]

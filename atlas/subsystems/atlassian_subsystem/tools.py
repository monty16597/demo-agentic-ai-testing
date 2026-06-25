"""The orchestrator's tools ARE its specialists.

`build_tools(model, checkpointer)` builds the Jira and Confluence specialists with the
SAME model the orchestrator uses (so the evaluation matrix swaps every agent at once)
and wraps each specialist's `.invoke` as a single delegation tool.
"""

from __future__ import annotations

from langchain.tools import tool

from atlas.helpers import last_message_text

from .confluence_agent.agent import build_confluence_agent
from .jira_agent.agent import build_jira_agent


def build_tools(*, checkpointer=None):
    # Each specialist builds itself with its OWN configured model (jira_model /
    # confluence_model) — not the orchestrator's.
    jira = build_jira_agent(checkpointer=checkpointer)
    confluence = build_confluence_agent(checkpointer=checkpointer)

    @tool(
        "jira_agent",
        description=(
            "Delegate a Jira task (search/read/create/comment/transition issues) to the "
            "Jira specialist. Pass ONE clear natural-language instruction."
        ),
    )
    def call_jira_agent(request: str) -> str:
        result = jira.invoke({"messages": [{"role": "user", "content": request}]})
        return last_message_text(result)

    @tool(
        "confluence_agent",
        description=(
            "Delegate a Confluence task (search/read/create/update pages and docs) to the "
            "Confluence specialist. Pass ONE clear natural-language instruction."
        ),
    )
    def call_confluence_agent(request: str) -> str:
        result = confluence.invoke({"messages": [{"role": "user", "content": request}]})
        return last_message_text(result)

    return [call_jira_agent, call_confluence_agent]

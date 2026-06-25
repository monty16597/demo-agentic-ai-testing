"""Confluence specialist's tools = leaf tools from atlas/tools/confluence."""

from atlas.tools.confluence.main import (
    create_confluence_page,
    get_confluence_page,
    search_confluence,
    update_confluence_page,
)

TOOLS = [
    search_confluence,
    get_confluence_page,
    create_confluence_page,
    update_confluence_page,
]

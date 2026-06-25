"""Confluence leaf tools — wrap the Atlassian SDK. Docstrings ARE the tool descriptions.

Hit a real Confluence (testing instance) using credentials from `.env`. Mocked in the
code-based evaluation; live in the LLM-as-judge evaluation.
"""

from __future__ import annotations

import json
from functools import lru_cache

from langchain.tools import tool

from atlas.config import get_logger, settings

log = get_logger(__name__)


@lru_cache
def _client():
    from atlassian import Confluence

    return Confluence(
        url=settings.confluence_url,
        username=settings.confluence_email,
        password=settings.confluence_api_token,
        cloud=True,
    )


def _err(action: str, exc: Exception) -> str:
    log.warning("confluence %s failed: %s", action, exc)
    return f"ERROR: confluence {action} failed: {exc}"


@tool
def search_confluence(text: str, limit: int = 10) -> str:
    """Full-text search Confluence pages. Returns matching page ids, titles, and spaces."""
    try:
        res = _client().cql(f'text ~ "{text}"', limit=limit)
        results = [
            {
                "id": r["content"]["id"],
                "title": r["content"]["title"],
                "type": r["content"]["type"],
            }
            for r in res.get("results", [])
        ]
        return json.dumps({"results": results})
    except Exception as exc:  # noqa: BLE001
        return _err("search", exc)


@tool
def get_confluence_page(page_id: str) -> str:
    """Fetch a Confluence page by id: title, space, and body (storage format)."""
    try:
        page = _client().get_page_by_id(page_id, expand="body.storage,space")
        return json.dumps(
            {
                "id": page["id"],
                "title": page["title"],
                "space": page.get("space", {}).get("key"),
                "body": page["body"]["storage"]["value"],
            }
        )
    except Exception as exc:  # noqa: BLE001
        return _err("get_page", exc)


@tool
def create_confluence_page(space_key: str, title: str, body: str) -> str:
    """Create a new Confluence page in a space. `body` is HTML/storage format. Returns the id."""
    try:
        page = _client().create_page(space=space_key, title=title, body=body)
        return json.dumps({"id": page["id"], "title": title, "created": True})
    except Exception as exc:  # noqa: BLE001
        return _err("create_page", exc)


@tool
def update_confluence_page(page_id: str, title: str, body: str) -> str:
    """Update an existing Confluence page's title/body (storage format)."""
    try:
        _client().update_page(page_id=page_id, title=title, body=body)
        return json.dumps({"id": page_id, "updated": True})
    except Exception as exc:  # noqa: BLE001
        return _err("update_page", exc)

"""Pure cross-cutting utilities. No business logic, no agent/tool imports."""

from __future__ import annotations

from typing import Any


def last_message_text(result: dict[str, Any]) -> str:
    """Extract the final assistant text from an agent `.invoke` result."""
    messages = result.get("messages", [])
    if not messages:
        return ""
    last = messages[-1]
    content = getattr(last, "content", last)
    if isinstance(content, list):  # some providers return content blocks
        return "".join(
            part.get("text", "") if isinstance(part, dict) else str(part)
            for part in content
        )
    return str(content)

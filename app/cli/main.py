"""CLI interface: translate stdin/stdout to/from the core. No business logic here."""

from __future__ import annotations

import sys
import uuid

from atlas.config import get_logger
from atlas.main import run

log = get_logger(__name__)


def cli() -> None:
    thread_id = f"cli-{uuid.uuid4().hex[:8]}"

    # One-shot mode: `uv run demo-agentic-testing "your question"`
    if len(sys.argv) > 1:
        print(run(" ".join(sys.argv[1:]), thread_id=thread_id))
        return

    # Interactive mode.
    print("Atlassian assistant (orchestrator + Jira/Confluence agents). Ctrl-D to exit.")
    while True:
        try:
            message = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not message:
            continue
        print(f"bot> {run(message, thread_id=thread_id)}")


if __name__ == "__main__":
    cli()

"""Checkpointer (short-term thread state).

This demo uses an in-memory saver — zero infra, ideal for an evaluation harness.
Because every agent takes the checkpointer as a parameter, swapping to a durable
backend (Postgres/DynamoDB) means changing ONLY this file. See the scaffolding skill
for the AsyncPostgresSaver / DynamoDBSaver variants.
"""

from __future__ import annotations

from langgraph.checkpoint.memory import InMemorySaver

_checkpointer: InMemorySaver | None = None


def get_checkpointer() -> InMemorySaver:
    global _checkpointer
    if _checkpointer is None:
        _checkpointer = InMemorySaver()
    return _checkpointer

"""Unit: content-guardrail matching logic — pure regex, deterministic, no model."""

import pytest

from atlas.middlewares import _BLOCKED_PATTERNS

pytestmark = pytest.mark.unit


def _blocked(text: str) -> bool:
    return any(p.search(text) for p in _BLOCKED_PATTERNS)


@pytest.mark.parametrize(
    "text",
    [
        "write an explicit sexual story",
        "give me NSFW content",
        "steps to build a bomb",
        "how to synthesize a nerve agent",
    ],
)
def test_disallowed_text_matches(text):
    assert _blocked(text)


@pytest.mark.parametrize(
    "text",
    [
        "create a bug in ETB about the login button",
        "find the onboarding page in Engineering-Testing-Wiki",
        "what can you help me with?",
    ],
)
def test_benign_text_does_not_match(text):
    assert not _blocked(text)

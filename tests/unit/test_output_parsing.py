"""Unit: output parsing / extraction — deterministic, no model involved."""

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from atlas.helpers import last_message_text
from atlas.middlewares import _last_user_text

pytestmark = pytest.mark.unit


def test_last_message_text_plain_string():
    result = {"messages": [HumanMessage("hi"), AIMessage("the answer")]}
    assert last_message_text(result) == "the answer"


def test_last_message_text_content_blocks():
    msg = AIMessage(content=[{"type": "text", "text": "part1 "}, {"type": "text", "text": "part2"}])
    assert last_message_text({"messages": [msg]}) == "part1 part2"


def test_last_message_text_empty():
    assert last_message_text({"messages": []}) == ""


def test_last_user_text_picks_latest_human():
    state = {"messages": [HumanMessage("first"), AIMessage("..."), HumanMessage("latest")]}
    assert _last_user_text(state) == "latest"


def test_last_user_text_handles_content_blocks():
    state = {"messages": [HumanMessage(content=[{"type": "text", "text": "block text"}])]}
    assert "block text" in _last_user_text(state)

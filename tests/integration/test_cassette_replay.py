"""Integration: drive the orchestrator from a recorded VCR-style cassette (no API)."""

import pytest

from atlas.subsystems.atlassian_subsystem import build_orchestrator
from tests import assertions as A
from tests.conftest import run_capturing
from tests.mocks import mock_orchestrator_tools
from tests.replay import from_cassette

pytestmark = pytest.mark.integration


def test_create_and_document_cassette():
    agent = build_orchestrator(from_cassette("create_and_document"), tools=mock_orchestrator_tools("happy"))
    answer, traj = run_capturing(agent, "create a bug and document it")
    A.assert_tool_sequence(traj, ["jira_agent", "confluence_agent"], exact=True)
    assert "ETB-42" in answer

"""Integration tier: orchestration logic against a REPLAY model + MOCKED tools.

Deterministic, fast, free, no API key — runs on every commit. The scripted model decides
what the agent "says" (which tool to call, when to stop); these tests assert the
orchestration EXECUTES that correctly: handoffs happen, ordering is preserved, results
flow back, failures are handled, and invariants hold. (Whether the real model makes the
RIGHT routing decision is a stochastic question — that lives in the e2e tier.)
"""

import pytest

from tests import reporting
from tests.conftest import freeze_world


@pytest.fixture(autouse=True)
def _freeze(monkeypatch):
    freeze_world(monkeypatch)


@pytest.fixture(autouse=True)
def _tag_integration(request):
    yield
    module = request.node.module.__name__.rsplit(".", 1)[-1]
    reporting.recorder.record_meta(
        request.node.nodeid, suite="integration", category=module.replace("test_", "")
    )

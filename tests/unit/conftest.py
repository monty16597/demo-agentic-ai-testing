"""Unit tier: fully deterministic, no API, no network. Runs on every commit.

Covers the parts with nothing stochastic about them: prompt templating, output
parsing/extraction, tool function implementations, routing/dispatch logic, and
state-machine transitions.
"""

import pytest

from tests import reporting
from tests.conftest import freeze_world


@pytest.fixture(autouse=True)
def _freeze(monkeypatch):
    freeze_world(monkeypatch)


@pytest.fixture(autouse=True)
def _tag_unit(request):
    yield
    module = request.node.module.__name__.rsplit(".", 1)[-1]
    reporting.recorder.record_meta(
        request.node.nodeid, suite="unit", category=module.replace("test_", "")
    )

"""End-to-end tier: the whole system against REAL models (and, where marked, real tools).

This is the thin top of the pyramid — non-deterministic, slow, costly — so it is graded
STATISTICALLY (pass@k over repeated runs) and meant to run nightly / pre-release, not on
every commit. No determinism freeze here: we accept and measure the variance.
"""

import pytest

from tests import reporting


@pytest.fixture(autouse=True)
def _tag_e2e(request):
    yield
    reporting.recorder.record_meta(request.node.nodeid, suite="e2e")

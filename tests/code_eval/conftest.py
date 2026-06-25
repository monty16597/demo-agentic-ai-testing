"""Auto-tag every code-based eval test with suite/category for the report, so the
trajectory section populates without each test recording it by hand. The tool sequence
itself is attached by run_capturing() via reporting.note_trajectory()."""

import pytest

from tests import reporting


@pytest.fixture(autouse=True)
def _tag_code_eval(request):
    yield
    module = request.node.module.__name__.rsplit(".", 1)[-1]  # e.g. test_jira_agent_trajectory
    reporting.recorder.record_meta(
        request.node.nodeid, suite="code_eval", category=module.replace("test_", "")
    )

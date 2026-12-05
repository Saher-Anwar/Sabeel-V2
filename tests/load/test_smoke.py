"""Load-level smoke test: the ``load`` marker is wired. The load tests themselves are k6 (07 T-1).

k6 scripts and thresholds arrive in M17. Until then this only proves the level exists, is applied by
directory and stays out of the default test run.
"""

import pytest


def test_load_level_marker_is_applied_by_directory(request: pytest.FixtureRequest) -> None:
    assert request.node.get_closest_marker("load") is not None
    assert request.node.get_closest_marker("unit") is None

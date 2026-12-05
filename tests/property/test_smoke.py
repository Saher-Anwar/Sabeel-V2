"""Property-level smoke test: Hypothesis runs on Python 3.14 with the ``pr`` profile (07 T-R4)."""

from datetime import UTC, datetime, timedelta

from hypothesis import given
from hypothesis import strategies as st

from tests.fakes import FrozenClock


@given(st.lists(st.integers(min_value=0, max_value=10**6), max_size=20))
def test_advancing_the_clock_is_additive_and_never_goes_back(seconds: list[int]) -> None:
    start = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)
    clock = FrozenClock(start)
    previous = clock.now()
    for step in seconds:
        clock.advance(timedelta(seconds=step))
        assert clock.now() >= previous
        previous = clock.now()
    assert clock.now() == start + timedelta(seconds=sum(seconds))

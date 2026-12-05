"""The fakes behave as the tests that use them will expect (07 §1)."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from tests.fakes import FakeMailer, FrozenClock, InMemoryQueue


def test_frozen_clock_stays_put_until_advanced() -> None:
    clock = FrozenClock(datetime(2026, 3, 1, 9, 0, tzinfo=UTC))
    assert clock.now() == clock.now()
    clock.advance(timedelta(hours=23))
    assert clock.now() == datetime(2026, 3, 2, 8, 0, tzinfo=UTC)


def test_frozen_clock_normalises_to_utc() -> None:
    halifax = timezone(timedelta(hours=-4))
    clock = FrozenClock(datetime(2026, 3, 1, 9, 0, tzinfo=halifax))
    assert clock.now() == datetime(2026, 3, 1, 13, 0, tzinfo=UTC)
    assert clock.now().tzinfo is UTC


def test_frozen_clock_rejects_naive_time_and_going_backwards() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        FrozenClock(datetime(2026, 3, 1, 9, 0))  # noqa: DTZ001  (the point of the test)
    clock = FrozenClock(datetime(2026, 3, 1, tzinfo=UTC))
    with pytest.raises(ValueError, match="forward only"):
        clock.advance(timedelta(seconds=-1))
    clock.set(datetime(2025, 1, 1, tzinfo=UTC))
    assert clock.now().year == 2025


def test_fifo_queue_needs_group_and_dedup_ids_and_drops_duplicates() -> None:
    queue = InMemoryQueue()
    with pytest.raises(ValueError, match="FIFO"):
        queue.publish("outbox.fifo", "1")
    first = queue.publish("outbox.fifo", "1", group_id="g", dedup_id="evt_1")
    again = queue.publish("outbox.fifo", "1", group_id="g", dedup_id="evt_1")
    assert again is first
    assert queue.pending("outbox.fifo") == [first]


def test_standard_queue_keeps_order_and_drains() -> None:
    queue = InMemoryQueue()
    queue.publish("notifications", "a")
    queue.publish("notifications", "b")
    assert [m.body for m in queue.drain("notifications")] == ["a", "b"]
    assert queue.pending("notifications") == []


def test_fake_mailer_records_what_it_is_asked_to_send() -> None:
    mailer = FakeMailer()
    mailer.send("parent@example.ca", "receipt", "ar", {"amount": 100})
    assert [(m.to, m.template, m.locale, m.data) for m in mailer.sent] == [
        ("parent@example.ca", "receipt", "ar", {"amount": 100})
    ]

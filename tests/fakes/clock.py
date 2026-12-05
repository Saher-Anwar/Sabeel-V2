"""``FrozenClock``: a ``Clock`` whose time only moves when the test says so (07 §1, 06 §2.1)."""

from datetime import UTC, datetime, timedelta


class FrozenClock:
    """Frozen, timezone-aware time. Stand-in for the ``Clock`` port (M2)."""

    def __init__(self, start: datetime) -> None:
        self._now = self._aware(start)

    @staticmethod
    def _aware(moment: datetime) -> datetime:
        if moment.tzinfo is None or moment.utcoffset() is None:
            raise ValueError("FrozenClock needs a timezone-aware datetime")
        return moment.astimezone(UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> None:
        """Move forward. Time never runs backwards in a test: use :meth:`set` to jump."""
        if delta < timedelta(0):
            raise ValueError("advance() moves forward only")
        self._now += delta

    def set(self, moment: datetime) -> None:
        self._now = self._aware(moment)

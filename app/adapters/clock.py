"""The system ``Clock`` (06 §2.1): the one place that reads the wall clock."""

from datetime import UTC, datetime


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)

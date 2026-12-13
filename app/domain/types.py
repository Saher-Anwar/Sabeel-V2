"""Shared value types: school calendar dates and pages (02 C-11, C-13)."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

SCHOOL_TIMEZONE = ZoneInfo("America/Halifax")


def school_date(moment: datetime) -> date:
    """The America/Halifax calendar day of ``moment`` (02 C-13: school dates)."""
    return moment.astimezone(SCHOOL_TIMEZONE).date()


PageKeys = tuple[datetime, uuid.UUID]
"""Keyset position: (created, id) of the last row of a page (02 C-11)."""


@dataclass(frozen=True)
class Page[T]:
    items: Sequence[T]
    next_after: PageKeys | None

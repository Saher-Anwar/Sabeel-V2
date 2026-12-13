"""Keyset pages ordered ``created DESC, id DESC`` (02 C-11): fetch ``limit + 1`` to know if more.

The authorization filter is part of ``statement``, so a forged cursor can only move inside the
rows the caller may see.
"""

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import Select, tuple_
from sqlalchemy.orm import InstrumentedAttribute, Session

Keys = tuple[datetime, uuid.UUID]


def keyset_page[T](
    session: Session,
    statement: Select[T],
    created: InstrumentedAttribute[datetime],
    row_id: InstrumentedAttribute[uuid.UUID],
    *,
    limit: int,
    after: Keys | None,
) -> tuple[Sequence[T], Keys | None]:
    """Rows after ``after`` and the keys of the last row when another page exists."""
    if after is not None:
        statement = statement.where(tuple_(created, row_id) < tuple_(*after))
    statement = statement.order_by(created.desc(), row_id.desc()).limit(limit + 1)
    rows = list(session.scalars(statement))
    if len(rows) <= limit:
        return rows, None
    rows = rows[:limit]
    last: Any = rows[-1]
    return rows, (getattr(last, created.key), getattr(last, row_id.key))

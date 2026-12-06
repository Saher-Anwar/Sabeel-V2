"""Status-guarded transitions (05 §6, ADR-11): the state check and the write are one statement.

``UPDATE … SET status = :new, version = version + 1 WHERE id = :id AND status = :expected``. Under
READ COMMITTED a second writer waits for the first, re-reads the row and then matches nothing,
so a stale writer changes 0 rows instead of overwriting (T-SM-04). The service turns ``False`` into
409 ``invalid_state``.
"""

import uuid
from collections.abc import Collection, Mapping
from enum import StrEnum
from typing import Any, cast

from sqlalchemy import CursorResult, Table, update
from sqlalchemy.orm import Session

from app.db.models.base import Base


def transition(
    session: Session,
    model: type[Base],
    row_id: uuid.UUID,
    *,
    expected: StrEnum | Collection[StrEnum],
    new: StrEnum,
    values: Mapping[str, Any] | None = None,
) -> bool:
    """Move one row from ``expected`` to ``new``; ``False`` when it was not in ``expected``.

    An ORM-enabled UPDATE: pending changes are flushed first, and a copy of the row already loaded
    in ``session`` gets the new status and version. ``version`` moves only where the table has one.
    """
    table = model.__table__
    if not isinstance(table, Table):
        raise TypeError(f"{model.__name__} is not mapped to one table")
    allowed = [expected] if isinstance(expected, StrEnum) else list(expected)
    changes: dict[str, Any] = {"status": new, **(values or {})}
    if "version" in table.c:
        changes["version"] = table.c.version + 1
    statement = (
        update(model)
        .where(table.c.id == row_id, table.c.status.in_(allowed))
        .values(changes)
        .execution_options(synchronize_session="fetch")
    )
    result = cast(CursorResult[Any], session.execute(statement))
    return result.rowcount == 1

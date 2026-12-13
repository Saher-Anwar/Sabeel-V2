"""``idempotency_key`` rows (02 C-9, 06 §2.3).

The key row is inserted first, inside the business transaction. A concurrent request with the same
key waits on ``uq_idempotency_scope``; under READ COMMITTED it then sees the committed row (and
replays it) or, if the first one rolled back, inserts normally. ``lock_timeout`` is 2 s only around
this insert, so a later ``FOR UPDATE`` wait is never reported as in-flight.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import delete, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.db.models import IdempotencyKey
from app.db.uow import sqlstate
from app.domain.enums import IdempotencyState
from app.domain.errors import IdempotencyInFlight

KEY_LOCK_TIMEOUT = "2s"
LOCK_NOT_AVAILABLE = "55P03"


def claim(
    session: Session,
    *,
    user_id: uuid.UUID,
    method: str,
    route: str,
    key: uuid.UUID,
    request_hash: bytes,
    expires_at: datetime,
) -> uuid.UUID | None:
    """Insert the key row; ``None`` when a committed row with this scope already exists."""
    statement = (
        insert(IdempotencyKey)
        .values(
            id=uuid.uuid7(),
            app_user_id=user_id,
            method=method,
            route=route,
            key=key,
            request_hash=request_hash,
            state=IdempotencyState.IN_FLIGHT,
            expires_at=expires_at,
        )
        .on_conflict_do_nothing(constraint="uq_idempotency_scope")
        .returning(IdempotencyKey.id)
    )
    session.execute(text(f"SET LOCAL lock_timeout = '{KEY_LOCK_TIMEOUT}'"))
    try:
        new_id = session.execute(statement).scalar_one_or_none()
    except OperationalError as error:
        if sqlstate(error) == LOCK_NOT_AVAILABLE:
            raise IdempotencyInFlight from error
        raise
    session.execute(text("SET LOCAL lock_timeout TO DEFAULT"))  # back to the role's 5 s
    return new_id


def existing(
    session: Session, *, user_id: uuid.UUID, method: str, route: str, key: uuid.UUID
) -> IdempotencyKey | None:
    return session.scalars(
        select(IdempotencyKey).where(
            IdempotencyKey.app_user_id == user_id,
            IdempotencyKey.method == method,
            IdempotencyKey.route == route,
            IdempotencyKey.key == key,
        )
    ).one_or_none()


def remove(session: Session, row_id: uuid.UUID) -> None:
    session.execute(delete(IdempotencyKey).where(IdempotencyKey.id == row_id))


def complete(session: Session, row_id: uuid.UUID, status: int, body: Any) -> None:
    session.execute(
        update(IdempotencyKey)
        .where(IdempotencyKey.id == row_id)
        .values(
            state=IdempotencyState.COMPLETED,
            response_status=status,
            response_body=body,
            in_flight_until=None,
        )
    )

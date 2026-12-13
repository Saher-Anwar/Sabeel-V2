"""Idempotency-Key wrapper for single-transaction commands (02 C-9, 06 §2.3, B-6).

The key row is claimed first, in the business transaction; the 2xx body is stored before commit,
so a replay can never see a half-written command, and a failure rolls the key back with
everything else (only 2xx are stored). The ``in_flight`` variant for commands that call Stripe
between two transactions comes with M9.
"""

import hashlib
import json
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from app.db.uow import Transaction, UnitOfWork
from app.domain.enums import IdempotencyState
from app.domain.errors import IdempotencyInFlight, IdempotencyKeyReused
from app.domain.ports import Clock
from app.repositories import idempotency as keys

KEY_LIFETIME = timedelta(hours=24)


def request_hash(body: Mapping[str, Any] | None) -> bytes:
    """sha256 of the canonical body: sorted keys, no whitespace (05 ``request_hash``)."""
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).digest()


@dataclass(frozen=True)
class IdemRequest:
    """Scope (user, method, path, key) plus the hash of the body it came with."""

    key: uuid.UUID
    method: str
    path: str
    request_hash: bytes


@dataclass(frozen=True)
class Outcome:
    status: int
    body: Any
    replayed: bool


Command = Callable[[Transaction], tuple[int, Any]]


def run_idempotent(
    uow: UnitOfWork, clock: Clock, idem: IdemRequest, user_id: uuid.UUID, command: Command
) -> Outcome:
    """Run ``command`` once per key: a replay returns the stored status and body."""

    def claim(tx: Transaction) -> uuid.UUID | None:
        return keys.claim(
            tx.session,
            user_id=user_id,
            method=idem.method,
            route=idem.path,
            key=idem.key,
            request_hash=idem.request_hash,
            expires_at=clock.now() + KEY_LIFETIME,
        )

    def work(tx: Transaction) -> Outcome:
        row_id = claim(tx)
        if row_id is None:
            row = keys.existing(
                tx.session, user_id=user_id, method=idem.method, route=idem.path, key=idem.key
            )
            if row is None:  # purged between the two statements: let the client retry
                raise IdempotencyInFlight
            if row.expires_at <= clock.now():
                keys.remove(tx.session, row.id)
                row_id = claim(tx)
                if row_id is None:
                    raise IdempotencyInFlight
            elif row.request_hash != idem.request_hash:
                raise IdempotencyKeyReused("This key was used with a different request body.")
            elif row.state is IdempotencyState.COMPLETED and row.response_status is not None:
                return Outcome(row.response_status, row.response_body, replayed=True)
            else:
                raise IdempotencyInFlight
        status, body = command(tx)
        keys.complete(tx.session, row_id, status, body)
        return Outcome(status, body, replayed=False)

    return uow.run(work)

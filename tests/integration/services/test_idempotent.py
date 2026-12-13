"""T-API-04 (service level): the branches only a race or a two-step command reaches."""

import uuid
from datetime import timedelta
from typing import Any

import pytest
from app.db.models import IdempotencyKey
from app.db.uow import Transaction, UnitOfWork
from app.domain.enums import IdempotencyState
from app.domain.errors import IdempotencyInFlight
from app.repositories import idempotency as keys
from app.services._idempotent import IdemRequest, request_hash, run_idempotent

from tests.factories import make_user
from tests.fakes import FrozenClock


def command(tx: Transaction) -> tuple[int, Any]:
    return 201, {"ok": True}


@pytest.fixture
def user_id(api: UnitOfWork) -> uuid.UUID:
    with api.transaction() as tx:
        return make_user(tx.session).id


def request() -> IdemRequest:
    return IdemRequest(uuid.uuid4(), "POST", "/v1/things", request_hash({"a": 1}))


@pytest.mark.tid("T-API-04")
def test_t_api_04_a_committed_in_flight_row_answers_409(
    api: UnitOfWork, clock: FrozenClock, user_id: uuid.UUID
) -> None:
    """The plan → call → settle commands (M9) leave an in_flight row committed."""
    idem = request()
    with api.transaction() as tx:
        tx.session.add(
            IdempotencyKey(
                app_user_id=user_id,
                method=idem.method,
                route=idem.path,
                key=idem.key,
                request_hash=idem.request_hash,
                state=IdempotencyState.IN_FLIGHT,
                expires_at=clock.now() + timedelta(hours=1),
            )
        )
    with pytest.raises(IdempotencyInFlight):
        run_idempotent(api, clock, idem, user_id, command)


@pytest.mark.tid("T-API-04")
def test_t_api_04_a_row_purged_between_the_two_statements_asks_for_a_retry(
    api: UnitOfWork, clock: FrozenClock, user_id: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(keys, "claim", lambda *_, **__: None)
    monkeypatch.setattr(keys, "existing", lambda *_, **__: None)
    with pytest.raises(IdempotencyInFlight):
        run_idempotent(api, clock, request(), user_id, command)


@pytest.mark.tid("T-API-04")
def test_t_api_04_an_expired_row_taken_by_another_request_first_is_in_flight(
    api: UnitOfWork, clock: FrozenClock, user_id: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    idem = request()
    assert run_idempotent(api, clock, idem, user_id, command).status == 201
    clock.advance(timedelta(hours=25))
    real_claim = keys.claim
    calls: list[int] = []

    def claim_then_lose(*args: Any, **kwargs: Any) -> uuid.UUID | None:
        calls.append(1)
        return real_claim(*args, **kwargs) if len(calls) == 1 else None

    monkeypatch.setattr(keys, "claim", claim_then_lose)
    with pytest.raises(IdempotencyInFlight):
        run_idempotent(api, clock, idem, user_id, command)

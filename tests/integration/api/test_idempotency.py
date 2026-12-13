"""T-API-04 (single-transaction commands; checkout and SetupIntent: M9), T-CON-02, T-CON-11."""

import threading
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from functools import partial
from typing import Any

import psycopg
import pytest
from app.db.models import IdempotencyKey, Role
from app.domain.enums import IdempotencyState
from httpx2 import Response
from sqlalchemy import func, select

from tests.conftest import Database
from tests.fakes import FrozenClock
from tests.integration.api.conftest import Harness, claims_of, client

ROLES = "/v1/admin/roles"


def body(name: str = "Librarian") -> dict[str, Any]:
    return {"name": name, "permissions": ["content.manage"]}


def count_roles(harness: Harness, name: str) -> int:
    with harness.uow.read() as tx:
        return (
            tx.session.scalar(select(func.count()).select_from(Role).where(Role.name == name)) or 0
        )


def key_rows(harness: Harness) -> list[tuple[IdempotencyState, int | None]]:
    with harness.uow.read() as tx:
        rows = tx.session.execute(
            select(IdempotencyKey.state, IdempotencyKey.response_status)
        ).all()
        return [(row.state, row.response_status) for row in rows]


@pytest.mark.tid("T-API-04")
def test_t_api_04_a_replay_returns_the_stored_response(harness: Harness) -> None:
    admin = harness.user("Admin")
    headers = {"Idempotency-Key": str(uuid.uuid4())}

    first = admin.http.post(ROLES, json=body(), headers=headers)
    second = admin.http.post(ROLES, json=body(), headers=headers)

    assert (first.status_code, second.status_code) == (201, 201)
    assert second.json() == first.json()
    assert second.headers["Idempotent-Replayed"] == "true"
    assert "Idempotent-Replayed" not in first.headers
    assert second.headers["Location"] == first.headers["Location"]
    assert count_roles(harness, "Librarian") == 1


@pytest.mark.tid("T-API-04")
def test_t_api_04_the_same_key_with_another_body_is_422(harness: Harness) -> None:
    admin = harness.user("Admin")
    headers = {"Idempotency-Key": str(uuid.uuid4())}
    assert admin.http.post(ROLES, json=body(), headers=headers).status_code == 201

    response = admin.http.post(ROLES, json=body("Other"), headers=headers)

    assert response.status_code == 422
    assert response.json()["code"] == "idempotency_key_reused"
    assert count_roles(harness, "Other") == 0


@pytest.mark.tid("T-API-04")
def test_t_api_04_keys_are_scoped_to_the_user(harness: Harness) -> None:
    one, two = harness.user("Admin"), harness.user("Admin")
    headers = {"Idempotency-Key": str(uuid.uuid4())}
    assert one.http.post(ROLES, json=body("A"), headers=headers).status_code == 201
    response = two.http.post(ROLES, json=body("B"), headers=headers)
    assert response.status_code == 201
    assert "Idempotent-Replayed" not in response.headers


@pytest.mark.tid("T-API-04")
@pytest.mark.parametrize(
    ("headers", "code"),
    [
        ({}, "idempotency_key_missing"),
        ({"Idempotency-Key": "not-a-uuid"}, "idempotency_key_invalid"),
        ({"Idempotency-Key": ""}, "idempotency_key_invalid"),
    ],
)
def test_t_api_04_a_missing_or_invalid_key_is_400(
    harness: Harness, headers: dict[str, str], code: str
) -> None:
    admin = harness.user("Admin")
    response = admin.http.post(ROLES, json=body(), headers=headers)
    assert response.status_code == 400
    assert response.json()["code"] == code
    assert count_roles(harness, "Librarian") == 0


@pytest.mark.tid("T-API-04")
def test_t_api_04_failures_are_not_stored_and_the_key_rolls_back(harness: Harness) -> None:
    admin = harness.user("Admin")
    headers = {"Idempotency-Key": str(uuid.uuid4())}
    taken = harness.role("Librarian", ["users.read"])

    failed = admin.http.post(ROLES, json=body(), headers=headers)
    assert failed.status_code == 409
    assert key_rows(harness) == []  # rolled back with the business transaction

    assert admin.http.delete(f"{ROLES}/{taken}").status_code == 204
    retried = admin.http.post(ROLES, json=body(), headers=headers)
    assert retried.status_code == 201
    assert "Idempotent-Replayed" not in retried.headers
    assert key_rows(harness) == [(IdempotencyState.COMPLETED, 201)]


@pytest.mark.tid("T-API-04")
def test_t_api_04_an_expired_key_runs_again(harness: Harness, clock: FrozenClock) -> None:
    admin = harness.user("Admin")
    headers = {"Idempotency-Key": str(uuid.uuid4())}
    assert admin.http.post(ROLES, json=body("A"), headers=headers).status_code == 201

    clock.advance(timedelta(hours=24, seconds=1))
    response = admin.http.post(ROLES, json=body("B"), headers=headers)

    assert response.status_code == 201
    assert response.json()["name"] == "B"
    assert len(key_rows(harness)) == 1


@pytest.mark.tid("T-API-04")
def test_t_api_04_a_key_still_in_flight_is_409_with_retry_after(
    harness: Harness, database: Database
) -> None:
    """Another transaction holds the uncommitted key row: the insert waits 2 s, then gives up."""
    admin = harness.user("Admin")
    key = uuid.uuid4()
    with psycopg.connect(database.dsn) as holder:
        holder.execute(
            "INSERT INTO app.idempotency_key (id, app_user_id, method, route, key, request_hash,"
            " state, expires_at) VALUES (uuidv7(), %s, 'POST', %s, %s, '\\x00', 'in_flight',"
            " now() + interval '1 day')",
            (admin.user_id, ROLES, key),
        )
        response = admin.http.post(ROLES, json=body(), headers={"Idempotency-Key": str(key)})
        holder.rollback()

    assert response.status_code == 409
    assert response.json()["code"] == "idempotency_in_flight"
    assert response.headers["Retry-After"] == "2"
    assert count_roles(harness, "Librarian") == 0


def parallel(calls: list[Callable[[], Response]]) -> list[Response]:
    """Start every call at once (a barrier), one thread and one app per call."""
    barrier = threading.Barrier(len(calls))

    def run(call: Callable[[], Response]) -> Response:
        barrier.wait()
        return call()

    with ThreadPoolExecutor(len(calls)) as pool:
        return list(pool.map(run, calls))


@pytest.mark.tid("T-CON-02")
def test_t_con_02_the_same_key_twenty_times_in_parallel_gives_one_row(
    make_harness: Callable[[], Harness],
) -> None:
    seed = make_harness()
    admin = seed.user("Admin")
    assert admin.sub is not None
    claims = claims_of(admin.sub, admin.email)
    headers = {"Idempotency-Key": str(uuid.uuid4())}
    clients = [client(make_harness().app, claims) for _ in range(20)]

    responses = parallel([partial(c.post, ROLES, json=body(), headers=headers) for c in clients])

    assert {r.status_code for r in responses} == {201}
    assert all(r.json() == responses[0].json() for r in responses)  # JSONB reorders keys
    assert sum("Idempotent-Replayed" not in r.headers for r in responses) == 1
    assert count_roles(seed, "Librarian") == 1
    assert key_rows(seed) == [(IdempotencyState.COMPLETED, 201)]


@pytest.mark.tid("T-CON-11")
def test_t_con_11_the_same_if_match_n_times_gives_one_200(
    make_harness: Callable[[], Harness],
) -> None:
    seed = make_harness()
    admin = seed.user("Admin")
    role_id = seed.role("Editors", ["content.manage"])
    etag = admin.http.get(f"{ROLES}/{role_id}").headers["ETag"]
    assert admin.sub is not None
    clients = [client(make_harness().app, claims_of(admin.sub, admin.email)) for _ in range(8)]

    responses = parallel(
        [
            partial(
                c.patch,
                f"{ROLES}/{role_id}",
                json={"description": f"v{n}"},
                headers={"If-Match": etag},
            )
            for n, c in enumerate(clients)
        ]
    )

    assert sorted(r.status_code for r in responses) == [200] + [412] * 7

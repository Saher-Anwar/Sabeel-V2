"""T-API-03: the problem body of every error class; validation errors never echo input (02 C-7)."""

import json
import uuid
from typing import Any

import pytest
from app.api.errors import PROBLEMS
from app.bootstrap import services_for
from app.db.engine import DbTarget, build_engine
from app.main import create_app
from app.services.container import Services
from httpx2 import Response

from tests.fakes import FrozenClock
from tests.integration.api.conftest import BASE_URL, SETTINGS, Harness, client, idem

CANARY = "CANARY-7f3e-do-not-echo"
PROBLEM_KEYS = {"type", "title", "status", "detail", "code", "request_id"}


def assert_problem(response: Response, status: int, code: str) -> dict[str, Any]:
    assert response.status_code == status, response.text
    assert response.headers["content-type"] == "application/problem+json"
    body: dict[str, Any] = response.json()
    assert set(body) >= PROBLEM_KEYS
    assert body["type"] == f"https://{BASE_URL.removeprefix('https://')}/problems/{code}"
    assert (body["status"], body["code"], body["title"]) == (status, code, PROBLEMS[code].title)
    assert body["request_id"] == response.headers["x-request-id"]
    assert CANARY not in response.text
    return body


@pytest.mark.tid("T-API-03")
def test_t_api_03_400_malformed_json(harness: Harness) -> None:
    admin = harness.user("Admin")
    response = admin.http.post(
        "/v1/admin/roles",
        content=b'{"name": "' + CANARY.encode() + b'", ',
        headers={**idem(), "content-type": "application/json"},
    )
    assert_problem(response, 400, "malformed_request")


@pytest.mark.tid("T-API-03")
def test_t_api_03_400_invalid_cursor(harness: Harness) -> None:
    admin = harness.user("Admin")
    response = admin.http.get("/v1/admin/roles", params={"cursor": CANARY})
    assert_problem(response, 400, "invalid_cursor")


@pytest.mark.tid("T-API-03")
def test_t_api_03_401_403_404_405(harness: Harness) -> None:
    assert_problem(harness.anonymous().http.get("/v1/admin/users"), 401, "unauthenticated")
    caller = harness.user()
    assert_problem(caller.http.get("/v1/admin/users"), 403, "forbidden")
    assert_problem(caller.http.get(f"/v1/{CANARY}"), 404, "not_found")
    admin = harness.user("Admin")
    assert_problem(admin.http.get(f"/v1/admin/users/{uuid.uuid4()}"), 404, "not_found")
    assert_problem(caller.http.put("/v1/me", json={}), 405, "method_not_allowed")


@pytest.mark.tid("T-API-03")
def test_t_api_03_a_malformed_path_id_is_422_and_not_echoed(harness: Harness) -> None:
    admin = harness.user("Admin")
    body = assert_problem(admin.http.get(f"/v1/admin/users/{CANARY}"), 422, "validation_failed")
    assert body["errors"] == [
        {"pointer": "/path/user_id", "code": "uuid_parsing", "detail": "The value must be a UUID."}
    ]


@pytest.mark.tid("T-API-03")
def test_t_api_03_413_body_too_large(harness: Harness) -> None:
    admin = harness.user("Admin")
    big = {"name": "x", "permissions": [], "description": CANARY * 3000}
    assert_problem(
        admin.http.post("/v1/admin/roles", json=big, headers=idem()), 413, "payload_too_large"
    )


@pytest.mark.tid("T-API-03")
def test_t_api_03_413_for_a_streamed_body_without_content_length(harness: Harness) -> None:
    """A chunked body is counted as it arrives (code review: it gave 400 malformed_request)."""
    admin = harness.user("Admin")
    big = json.dumps({"name": "x", "permissions": [], "description": CANARY * 3000}).encode()
    chunks = iter([big[i : i + 4096] for i in range(0, len(big), 4096)])
    response = admin.http.post(
        "/v1/admin/roles",
        content=chunks,
        headers={**idem(), "content-type": "application/json"},
    )
    assert "content-length" not in {k.lower() for k in response.request.headers}
    assert_problem(response, 413, "payload_too_large")


@pytest.mark.tid("T-API-03")
def test_t_api_03_422_validation_lists_pointers_and_never_echoes_input(harness: Harness) -> None:
    admin = harness.user("Admin")
    response = admin.http.post(
        "/v1/admin/roles",
        json={"name": CANARY * 10, "permissions": [CANARY], "colour": CANARY},
        headers=idem(),
    )
    body = assert_problem(response, 422, "validation_failed")
    assert {e["pointer"] for e in body["errors"]} == {
        "/name",
        "/permissions/0",
        "/colour",
    }
    assert all(set(e) == {"pointer", "code", "detail"} for e in body["errors"])


@pytest.mark.tid("T-API-03")
@pytest.mark.parametrize(
    "params", [{"limit": "101"}, {"limit": "0"}, {"colour": "red"}, {"limit": CANARY}]
)
def test_t_api_03_422_for_bad_or_unknown_query_parameters(
    harness: Harness, params: dict[str, str]
) -> None:
    admin = harness.user("Admin")
    assert_problem(admin.http.get("/v1/admin/roles", params=params), 422, "validation_failed")


@pytest.mark.tid("T-API-03")
def test_t_api_03_500_never_leaks_the_message(engine_as: Any, clock: FrozenClock) -> None:
    services = services_for(engine_as("app_api"), clock)

    class Exploding:
        def resolve(self, *_: object) -> None:
            raise RuntimeError(CANARY)

    broken = Services(clock, services.health, Exploding(), services.rbac)  # type: ignore[arg-type]
    app = create_app(SETTINGS, build_services=lambda: broken)
    response = client(app, {"sub": str(uuid.uuid4()), "email": "a@example.test"}).get("/v1/me")
    body = assert_problem(response, 500, "internal_error")
    assert body["detail"] is None


@pytest.mark.tid("T-API-03")
def test_t_api_03_503_when_the_database_is_down(clock: FrozenClock) -> None:
    dead = build_engine(DbTarget("127.0.0.1", 1, "sabeel", "app_api", sslmode="disable"), str)
    services = services_for(dead, clock)
    app = create_app(SETTINGS, build_services=lambda: services)

    health = client(app, None).get("/v1/health")
    body = assert_problem(health, 503, "service_unavailable")
    assert body["checks"] == {"db": "fail"}
    assert health.headers["Retry-After"]

    me = client(app, {"sub": str(uuid.uuid4()), "email": "a@example.test"}).get("/v1/me")
    assert_problem(me, 503, "service_unavailable")
    assert me.headers["Retry-After"] == "5"


def test_health_is_public_and_checks_the_database(harness: Harness) -> None:
    response = harness.anonymous().http.get("/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"db": "ok"}}


def test_x_request_id_is_echoed_when_it_is_a_uuid(harness: Harness) -> None:
    mine = str(uuid.uuid4())
    http = harness.anonymous().http
    assert http.get("/v1/health", headers={"X-Request-Id": mine}).headers["x-request-id"] == mine
    other = http.get("/v1/health", headers={"X-Request-Id": CANARY}).headers["x-request-id"]
    assert other.startswith("gw-")  # the gateway request id instead

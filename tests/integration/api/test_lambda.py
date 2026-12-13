"""T-API-08: the Lambda handler with real HTTP API v2 events (02 C-18, ADR-01).

The handler module is imported fresh with the test database in the environment, so the path is
the one Lambda runs: settings → ``create_app`` → Mangum → ``bootstrap.build_services``.
"""

import base64
import copy
import importlib
import json
import sys
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from app.observability.logging import LOGGER
from app.settings import get_settings

from tests.conftest import ROLE_PASSWORD, Database
from tests.integration.api.conftest import Logs

SAMPLE = Path(__file__).resolve().parents[2] / "data" / "apigw" / "v2_jwt_get.json"
Handler = Callable[[dict[str, Any], Any], dict[str, Any]]


@pytest.fixture
def handler(database: Database, environ: Callable[..., None]) -> Iterator[Handler]:
    environ(
        SABEEL_ENVIRONMENT="ci",
        SABEEL_NOTIFICATIONS_MODE="off",
        SABEEL_DB_AUTH="password",
        SABEEL_DB_HOST=database.server.host,
        SABEEL_DB_PORT=str(database.server.port),
        SABEEL_DB_NAME=database.name,
        SABEEL_DB_USER="app_api",
        SABEEL_DB_PASSWORD=ROLE_PASSWORD,
    )
    get_settings.cache_clear()
    sys.modules.pop("app.entrypoints.api", None)
    module = importlib.import_module("app.entrypoints.api")
    try:
        yield module.handler
    finally:
        module.after_restore()  # disposes the pool, as after a SnapStart restore
        sys.modules.pop("app.entrypoints.api", None)
        get_settings.cache_clear()


def event(
    method: str,
    path: str,
    *,
    sub: uuid.UUID | None = None,
    email: str | None = None,
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    found: dict[str, Any] = copy.deepcopy(json.loads(SAMPLE.read_text()))
    found["rawPath"] = found["requestContext"]["http"]["path"] = path
    found["requestContext"]["http"]["method"] = method
    found["requestContext"]["requestId"] = f"req{uuid.uuid4().hex[:10]}="
    if sub is None:
        del found["requestContext"]["authorizer"]
        del found["headers"]["authorization"]
    else:
        claims = found["requestContext"]["authorizer"]["jwt"]["claims"]
        claims["sub"] = claims["username"] = str(sub)
        if email is None:
            del claims["email"]
        else:
            claims["email"] = email
    if body is not None:
        found["body"] = base64.b64encode(body).decode()
        found["isBase64Encoded"] = True
        found["headers"]["content-length"] = str(len(body))
        found["headers"]["content-type"] = "application/json"
    found["headers"].update(headers or {})
    return found


@pytest.mark.tid("T-API-08")
def test_t_api_08_claims_reach_the_route_and_the_request_id_is_the_gateways(
    handler: Handler, logs: Logs
) -> None:
    sent = event("GET", "/v1/me", sub=uuid.uuid4(), email="lambda@example.test")

    response = handler(sent, None)

    assert response["statusCode"] == 200
    assert json.loads(response["body"])["email"] == "lambda@example.test"
    request_id = sent["requestContext"]["requestId"]
    assert response["headers"]["x-request-id"] == request_id
    [line] = logs.named("http.request")
    assert line["route"] == "/v1/me"
    assert line["correlation_id"] == request_id
    assert (line["status"], line["method"], line["route_class"]) == (200, "GET", "standard")
    assert "lambda@example.test" not in logs.text


@pytest.mark.tid("T-API-08")
def test_t_api_08_the_log_names_the_route_template_not_the_path(
    handler: Handler, logs: Logs
) -> None:
    role_id = uuid.uuid4()
    response = handler(
        event("GET", f"/v1/admin/roles/{role_id}", sub=uuid.uuid4(), email="x@example.test"), None
    )
    assert response["statusCode"] == 403
    [line] = logs.named("http.request")
    assert line["route"] == "/v1/admin/roles/{role_id}"
    assert str(role_id) not in logs.text


@pytest.mark.tid("T-API-08")
def test_t_api_08_an_unknown_route_is_a_404_problem(handler: Handler, logs: Logs) -> None:
    response = handler(event("GET", "/v1/nothing-here"), None)
    assert response["statusCode"] == 404
    assert response["headers"]["content-type"] == "application/problem+json"
    assert json.loads(response["body"])["code"] == "not_found"
    [line] = logs.named("http.request")
    assert line["route"] == "unmatched"


@pytest.mark.tid("T-API-08")
def test_t_api_08_a_base64_body_is_decoded(handler: Handler) -> None:
    sub = uuid.uuid4()
    assert (
        handler(event("GET", "/v1/me", sub=sub, email="b64@example.test"), None)["statusCode"]
        == 200
    )
    me = handler(event("GET", "/v1/me", sub=sub, email="b64@example.test"), None)
    etag = me["headers"]["etag"]

    patched = handler(
        event(
            "PATCH",
            "/v1/me",
            sub=sub,
            email="b64@example.test",
            body=json.dumps({"first_name": "Maryam"}).encode(),
            headers={"if-match": etag},
        ),
        None,
    )

    assert patched["statusCode"] == 200, patched["body"]
    assert json.loads(patched["body"])["first_name"] == "Maryam"


@pytest.mark.tid("T-API-08")
def test_t_api_08_public_health_without_an_authorizer(handler: Handler) -> None:
    response = handler(event("GET", "/v1/health"), None)
    assert response["statusCode"] == 200
    assert json.loads(response["body"])["checks"] == {"db": "ok"}


@pytest.mark.tid("T-API-08")
def test_t_api_08_keys_of_one_invocation_never_reach_the_next(handler: Handler, logs: Logs) -> None:
    LOGGER.append_keys(leftover="from-a-previous-invocation")
    handler(event("GET", "/v1/health"), None)
    assert all("leftover" not in r for r in logs.named("http.request"))

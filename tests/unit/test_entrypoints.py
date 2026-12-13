"""``create_app`` and the Lambda entrypoints under Python 3.14 (06 B-R4: Mangum, FastAPI)."""

import importlib
import sys
from collections.abc import Callable

import pytest
from app.main import create_app
from app.settings import Environment, NotificationsMode, Settings, get_settings

SetEnv = Callable[..., None]


def make_settings(environment: Environment) -> Settings:
    return Settings(environment=environment, notifications_mode=NotificationsMode.OFF)


def test_docs_and_openapi_are_on_outside_prod() -> None:
    app = create_app(make_settings(Environment.CI))
    assert app.openapi_url == "/openapi.json"
    assert app.docs_url == "/docs"


def test_docs_and_openapi_are_off_in_prod() -> None:
    """02 C-15."""
    app = create_app(make_settings(Environment.PROD))
    assert app.openapi_url is None
    assert app.docs_url is None
    assert app.redoc_url is None


def test_create_app_reads_the_environment_by_default(environ: SetEnv) -> None:
    environ(SABEEL_ENVIRONMENT="prod", SABEEL_NOTIFICATIONS_MODE="live")
    get_settings.cache_clear()
    try:
        assert create_app().openapi_url is None
    finally:
        get_settings.cache_clear()


def api_gateway_v2_event(path: str) -> dict[str, object]:
    return {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": path,
        "rawQueryString": "",
        "headers": {"host": "example.execute-api.us-east-1.amazonaws.com"},
        "requestContext": {
            "accountId": "123456789012",
            "apiId": "api",
            "domainName": "example.execute-api.us-east-1.amazonaws.com",
            "domainPrefix": "example",
            "http": {
                "method": "GET",
                "path": path,
                "protocol": "HTTP/1.1",
                "sourceIp": "203.0.113.9",
                "userAgent": "pytest",
            },
            "requestId": "request-1",
            "routeKey": "$default",
            "stage": "$default",
            "time": "05/Dec/2026:12:00:00 +0000",
            "timeEpoch": 1796472000000,
        },
        "isBase64Encoded": False,
    }


def test_api_handler_answers_an_unknown_route_with_404_under_python_314(environ: SetEnv) -> None:
    """Old Mangum called ``asyncio.get_event_loop()``, which raises on 3.14 (06 B-R4)."""
    environ(SABEEL_ENVIRONMENT="ci", SABEEL_NOTIFICATIONS_MODE="off")
    get_settings.cache_clear()
    sys.modules.pop("app.entrypoints.api", None)
    try:
        handler = importlib.import_module("app.entrypoints.api").handler
        response = handler(api_gateway_v2_event("/v1/nothing"), None)
    finally:
        sys.modules.pop("app.entrypoints.api", None)
        get_settings.cache_clear()
    assert response["statusCode"] == 404


def test_api_handler_refuses_to_start_with_a_bad_environment(environ: SetEnv) -> None:
    """A bad deploy fails at import, which is the cold start (06 §2.5)."""
    environ(
        SABEEL_ENVIRONMENT="staging", SABEEL_NOTIFICATIONS_MODE="log", SABEEL_DB_AUTH="password"
    )
    get_settings.cache_clear()
    sys.modules.pop("app.entrypoints.api", None)
    try:
        with pytest.raises(ValueError, match="db_auth=password is refused"):
            importlib.import_module("app.entrypoints.api")
    finally:
        sys.modules.pop("app.entrypoints.api", None)
        get_settings.cache_clear()


def test_auth_triggers_fail_closed_on_an_unhandled_trigger() -> None:
    """UserMigration runs only during the cutover (M15); until then it blocks."""
    from app.entrypoints.auth_triggers import handler

    with pytest.raises(NotImplementedError):
        handler({"triggerSource": "UserMigration_Authentication"}, None)

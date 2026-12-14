"""T-API-07 (route walk), T-TEN-01 (no account in the spec) and the route tables against 02."""

import json
import re
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from app.api import deps
from app.api.router import IDEMPOTENCY_EXEMPT, PUBLIC_ROUTES, STRIPE_ROUTES, api_routes, route_class
from app.main import create_app
from app.settings import Environment, NotificationsMode, Settings
from fastapi import FastAPI
from fastapi.routing import APIRoute

from tests.oracles.permissions import route_access, same_route, stripe_routes, template

SETTINGS = Settings(environment=Environment.CI, notifications_mode=NotificationsMode.OFF)


@pytest.fixture(scope="module")
def app() -> FastAPI:
    return create_app(SETTINGS, build_services=lambda: pytest.fail("no services in a route walk"))


def calls(route: APIRoute) -> Iterator[Callable[..., Any]]:
    """Every dependency callable of the route, depth first."""
    stack = list(route.dependant.dependencies)
    while stack:
        dependant = stack.pop()
        if dependant.call is not None:
            yield dependant.call
        stack.extend(dependant.dependencies)


def required_permission(route: APIRoute) -> str | None:
    found = [getattr(c, "sabeel_permission", None) for c in calls(route)]
    values = {str(p.value) for p in found if p is not None}
    assert len(values) <= 1, f"{route.path}: two permission checks"
    return values.pop() if values else None


def endpoints(app: FastAPI) -> Iterator[tuple[str, str, APIRoute]]:
    for route in api_routes(app.routes):
        for method in sorted(route.methods or ()):
            yield method, route.path, route


@pytest.mark.tid("T-API-07")
def test_t_api_07_every_route_is_guarded_or_public(app: FastAPI) -> None:
    for method, path, route in endpoints(app):
        permission = required_permission(route)
        if (method, path) in PUBLIC_ROUTES:
            assert permission is None, f"{method} {path} is public but has require()"
            assert route.openapi_extra == {"x-permission": "public"}
        else:
            assert permission is not None, f"{method} {path}: no require() and not public"
            assert route.openapi_extra == {"x-permission": permission}


@pytest.mark.tid("T-API-07")
def test_t_api_07_every_post_has_the_idempotency_dependency(app: FastAPI) -> None:
    for method, path, route in endpoints(app):
        has_key = deps.idempotency_key in set(calls(route))
        if method == "POST" and (method, path) not in IDEMPOTENCY_EXEMPT:
            assert has_key, f"POST {path} lacks Idempotency-Key"
        elif method != "POST":
            assert not has_key, f"{method} {path} must not ask for Idempotency-Key"


@pytest.mark.tid("T-API-07")
def test_t_api_07_x_permission_is_in_the_spec(app: FastAPI) -> None:
    spec = app.openapi()
    for method, path, route in endpoints(app):
        operation = spec["paths"][path][method.lower()]
        assert operation["x-permission"] == route.openapi_extra["x-permission"]  # type: ignore[index]


@pytest.mark.tid("T-API-07")
def test_t_api_07_the_stripe_route_class_is_exactly_the_11_routes_of_api_r2() -> None:
    documented = stripe_routes()
    assert len(documented) == 11
    for doc in documented:
        matching = [code for code in STRIPE_ROUTES if same_route(doc, code)]
        assert len(matching) == 1, f"{doc} names {matching}"
    assert len(STRIPE_ROUTES) == 11
    assert all(route_class(m, p) == "stripe" for m, p in STRIPE_ROUTES)
    assert route_class("GET", "/v1/me") == "standard"
    assert route_class("GET", None) == "standard"


@pytest.mark.tid("T-API-07")
def test_every_route_matches_the_auth_column_of_02() -> None:
    """The code's guard equals the documented one (02 §3 is the oracle)."""
    app = create_app(SETTINGS, build_services=lambda: pytest.fail("unused"))
    documented = route_access()
    for method, path, route in endpoints(app):
        doc = documented.get((method, template(path)))
        assert doc is not None, f"{method} {path} is not in 02 §3"
        expected = doc.access
        assert expected is not None, f"{method} {path}: the oracle cannot read '{doc.cell}'"
        actual = "public" if (method, path) in PUBLIC_ROUTES else required_permission(route)
        assert actual == expected, f"{method} {path}"


def test_public_routes_are_the_11_of_02() -> None:
    documented = {key for key, value in route_access().items() if value.access == "public"}
    assert len(PUBLIC_ROUTES) == 11
    assert {(m, template(p)) for m, p in PUBLIC_ROUTES} == documented


GATEWAY_PUBLIC_ROUTES = Path(__file__).parents[3] / "infra/modules/http_api/public_routes.json"
# 02 C-14: public GETs 10/20, the Stripe destination 25/50, the guest checkout 2/5.
C14_THROTTLES = {
    ("POST", "/v1/stripe/events"): {"rate": 25, "burst": 50},
    ("POST", "/v1/public/checkout-sessions"): {"rate": 2, "burst": 5},
}


def test_the_gateway_public_routes_are_public_routes_with_c14_throttles() -> None:
    gateway = json.loads(GATEWAY_PUBLIC_ROUTES.read_text())
    routes = {tuple(key.split(" ", 1)): value for key, value in gateway.items()}
    assert set(routes) == PUBLIC_ROUTES
    for route, throttle in routes.items():
        assert throttle == C14_THROTTLES.get(route, {"rate": 10, "burst": 20}), route


_ACCOUNT = re.compile(r"account|stripe[_-]?context|^acct", re.IGNORECASE)
# The registry and the ignore list name accounts by design (FR-15, 08 P2-5); nothing else may.
REGISTRY_PREFIXES = ("/v1/admin/stripe-accounts", "/v1/admin/ignored-stripe-accounts")


def _field_names(spec: dict[str, Any], schema: dict[str, Any], seen: set[str]) -> Iterator[str]:
    ref = schema.get("$ref")
    if ref:
        name = ref.rsplit("/", 1)[1]
        if name not in seen:
            seen.add(name)
            yield from _field_names(spec, spec["components"]["schemas"][name], seen)
        return
    for key, child in schema.get("properties", {}).items():
        yield key
        yield from _field_names(spec, child, seen)
    for part in ("items", "additionalProperties"):
        if isinstance(schema.get(part), dict):
            yield from _field_names(spec, schema[part], seen)
    for part in ("anyOf", "oneOf", "allOf"):
        for child in schema.get(part, []):
            yield from _field_names(spec, child, seen)


@pytest.mark.tid("T-TEN-01")
def test_t_ten_01_no_request_field_names_an_account_or_a_context(app: FastAPI) -> None:
    spec = app.openapi()
    for path, operations in spec["paths"].items():
        if path.startswith(REGISTRY_PREFIXES):
            continue
        assert not _ACCOUNT.search(path), path
        for method, operation in operations.items():
            names = [p["name"] for p in operation.get("parameters", [])]
            body = operation.get("requestBody", {}).get("content", {})
            for media in body.values():
                names += list(_field_names(spec, media["schema"], set()))
            offending = [n for n in names if _ACCOUNT.search(n)]
            assert not offending, f"{method.upper()} {path}: {offending}"

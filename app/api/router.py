"""``guard(permission)``: one value for ``Depends(require(p))`` and ``x-permission`` (06 §1).

Also the route lists the gateway and the metrics depend on: the 11 public routes of 02 §2 (the
only ones without the JWT authorizer) and the 11 routes that wait on Stripe (02 API-R2, latency
class ``stripe``, 08 P2-15).
"""

from collections.abc import Iterable, Iterator
from typing import Any

from fastapi import Depends
from fastapi.routing import APIRoute
from starlette.routing import BaseRoute

from app.api.deps import require
from app.domain.rbac.permissions import Access, Permission

PUBLIC_ROUTES: frozenset[tuple[str, str]] = frozenset(
    {
        ("GET", "/v1/health"),
        ("POST", "/v1/stripe/events"),
        ("GET", "/v1/products"),
        ("GET", "/v1/products/{product_id}"),
        ("GET", "/v1/categories"),
        ("GET", "/v1/categories/{category_id}"),
        ("GET", "/v1/partners"),
        ("GET", "/v1/partners/{partner_id}"),
        ("GET", "/v1/ramadan-configs/{year}"),
        ("POST", "/v1/public/checkout-sessions"),
        ("GET", "/v1/public/checkout-sessions/{attempt_id}"),
    }
)

STRIPE_ROUTES: frozenset[tuple[str, str]] = frozenset(
    {
        ("POST", "/v1/checkout-sessions"),
        ("GET", "/v1/checkout-sessions/{attempt_id}"),
        ("POST", "/v1/public/checkout-sessions"),
        ("GET", "/v1/public/checkout-sessions/{attempt_id}"),
        ("POST", "/v1/setup-intents"),
        ("POST", "/v1/student-applications/{application_id}/setup-intents"),
        ("PUT", "/v1/student-applications/{application_id}/payment-method"),
        ("POST", "/v1/book-fees/{book_fee_id}/checkout-sessions"),
        ("GET", "/v1/payment-methods"),
        ("POST", "/v1/billing-portal-sessions"),
        ("POST", "/v1/membership-applications/{application_id}/withdraw"),
    }
)

# Idempotency-Key is required on every POST except these two (02 C-9).
IDEMPOTENCY_EXEMPT: frozenset[tuple[str, str]] = frozenset(
    {("POST", "/v1/stripe/events"), ("POST", "/v1/uploads")}
)


def api_routes(routes: Iterable[BaseRoute]) -> Iterator[APIRoute]:
    """Every APIRoute, also inside the routers ``include_router`` keeps (FastAPI 0.166)."""
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        nested = getattr(route, "original_router", None)
        if nested is not None:
            yield from api_routes(nested.routes)


def route_class(method: str, template: str | None) -> str:
    """``stripe`` for the routes that wait on Stripe (p99 < 3 s), ``standard`` otherwise."""
    return "stripe" if (method, template) in STRIPE_ROUTES else "standard"


PROBLEM_REF = {"$ref": "#/components/schemas/Problem"}
PROBLEM_RESPONSES: dict[int | str, dict[str, Any]] = {
    "4XX": {"description": "Client error (problem+json, 02 C-7)"},
    "5XX": {"description": "Server error (problem+json, 02 C-7)"},
}


def guard(permission: Permission | Access) -> dict[str, Any]:
    """Route keyword arguments: the permission check and its ``x-permission`` spec entry."""
    return {
        "dependencies": [Depends(require(permission))],
        "openapi_extra": {"x-permission": permission.value},
        "responses": PROBLEM_RESPONSES,
    }


def public() -> dict[str, Any]:
    """Route keyword arguments for one of the 11 public routes (02 §2)."""
    return {"openapi_extra": {"x-permission": Access.PUBLIC.value}, "responses": PROBLEM_RESPONSES}

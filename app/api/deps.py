"""Claims → Principal, ``require(permission)``, the Idempotency-Key and If-Match headers (06 §1).

Identity is not middleware: ``sub`` and ``email`` come from the API Gateway authorizer claims that
Mangum puts in ``scope["aws.event"]`` (tests inject the same scope, 07 §2). ``current_principal``
resolves the caller once per request in a short transaction that closes before the route runs, so
the route's own transaction gets the one pooled connection (06 §2.2, T-ARC-06).
"""

import re
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from threading import Lock
from typing import Annotated, Any

from fastapi import Depends, Header, Request
from fastapi.exceptions import RequestValidationError

from app.api.errors import ApiProblem
from app.domain.errors import PermissionDenied
from app.domain.rbac.permissions import Access, Permission
from app.domain.rbac.principal import Principal
from app.services.container import Services

_build_lock = Lock()


def get_services(request: Request) -> Services:
    """The Container of this process, built on first use (no connection is opened by building)."""
    state = request.app.state
    services: Services | None = getattr(state, "services", None)
    if services is None:
        with _build_lock:
            services = getattr(state, "services", None)
            if services is None:
                services = state.build_services()
                state.services = services
    return services


ServicesDep = Annotated[Services, Depends(get_services)]


def claims(request: Request) -> Mapping[str, Any]:
    """The JWT claims the HTTP API authorizer validated; empty on a public or local request."""
    event = request.scope.get("aws.event") or {}
    found = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims")
    return found if isinstance(found, Mapping) else {}


def current_principal(request: Request, services: ServicesDep) -> Principal:
    values = claims(request)
    try:
        sub = uuid.UUID(str(values["sub"]))
    except KeyError, ValueError:
        raise ApiProblem("unauthenticated") from None
    email = values.get("email")
    return services.identity.resolve(sub, email if isinstance(email, str) else None)


PrincipalDep = Annotated[Principal, Depends(current_principal)]


def require(permission: Permission | Access) -> Callable[[Principal], Principal]:
    """A dependency that passes only when the caller holds ``permission`` (deny by default)."""

    def check(principal: PrincipalDep) -> Principal:
        if not principal.holds(permission):
            raise PermissionDenied
        return principal

    check.sabeel_permission = permission  # type: ignore[attr-defined]  # read by the route walk
    return check


# --- Idempotency-Key (02 C-9) -----------------------------------------------------------------


@dataclass(frozen=True)
class IdemHeader:
    """The client's key and the request it scopes (user is added by the service)."""

    key: uuid.UUID
    method: str
    path: str


def idempotency_key(
    request: Request,
    key: Annotated[
        uuid.UUID,
        Header(
            alias="Idempotency-Key",
            description="UUID; a retry with the same key and body replays the stored response.",
        ),
    ],
) -> IdemHeader:
    """Required on every POST but two (02 C-9). Missing or not a UUID → 400, see errors.py."""
    return IdemHeader(key=key, method=request.method, path=request.url.path)


IdemDep = Annotated[IdemHeader, Depends(idempotency_key)]

# --- ETag and If-Match (02 C-9a) ---------------------------------------------------------------

_ETAG = re.compile(r'^"(\d{1,10})"$')  # strong comparison (RFC 9110 §13.1.1): W/ never matches


def etag(version: int) -> str:
    return f'"{version}"'


def if_match(
    value: Annotated[
        str,
        Header(alias="If-Match", description="The ETag of the version being changed (02 C-9a)."),
    ],
) -> int | None:
    """The expected version; ``None`` (→ 412) for anything else, ``*`` and weak tags included."""
    found = _ETAG.match(value.strip())
    return int(found.group(1)) if found else None


IfMatchDep = Annotated[int | None, Depends(if_match)]


# --- unknown query parameters (02 C-12) --------------------------------------------------------


def _query_aliases(dependant: Any) -> set[str]:
    names = {param.alias for param in dependant.query_params}
    for sub in dependant.dependencies:
        names |= _query_aliases(sub)
    return names


def _query_names(route: Any) -> frozenset[str]:
    names: frozenset[str] | None = getattr(route, "sabeel_query_names", None)
    if names is None:
        names = frozenset(_query_aliases(route.dependant))
        route.sabeel_query_names = names
    return names


def reject_unknown_query(request: Request) -> None:
    """An unknown query parameter → 422 (02 C-12), so a typo never silently widens a list."""
    route = request.scope.get("route")
    if route is None:
        return
    unknown = sorted(set(request.query_params) - _query_names(route))
    if unknown:
        raise RequestValidationError(
            [{"type": "extra_forbidden", "loc": ("query", name), "msg": ""} for name in unknown]
        )

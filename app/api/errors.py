"""Exception → problem+json (RFC 9457, 02 C-7, C-7a, 06 §2.6).

Every error the app produces has ``type``, ``title``, ``status``, ``detail``, ``code`` and
``request_id``; 422 adds ``errors[{pointer, code, detail}]``. Titles and details are fixed text:
input is never echoed, and nothing from a library message reaches the client.
"""

import re
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any, cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.domain import errors as domain
from app.observability.context import get_correlation_id

PROBLEM_JSON = "application/problem+json"
DEFAULT_API_HOST = "api.invalid"  # outside a request (never served)
_HOST = re.compile(r"^[A-Za-z0-9.-]{1,253}(?::\d{1,5})?$")
_API_HOST: ContextVar[str] = ContextVar("api_host", default=DEFAULT_API_HOST)


@contextmanager
def api_host_scope(host: str | None) -> Iterator[None]:
    """The domain of ``type`` URIs (02 C-7): the Host API Gateway received, if well formed."""
    token = _API_HOST.set(host.lower() if host and _HOST.match(host) else DEFAULT_API_HOST)
    try:
        yield
    finally:
        _API_HOST.reset(token)


@dataclass(frozen=True)
class ProblemKind:
    status: int
    title: str


# code → status and fixed title. The codes are the stable enum of 02 C-7.
PROBLEMS: Mapping[str, ProblemKind] = {
    "malformed_request": ProblemKind(400, "The request could not be read"),
    "idempotency_key_missing": ProblemKind(400, "Idempotency-Key header is required"),
    "idempotency_key_invalid": ProblemKind(400, "Idempotency-Key must be a UUID"),
    "invalid_cursor": ProblemKind(400, "The cursor is not valid for this request"),
    "unauthenticated": ProblemKind(401, "Authentication is required"),
    "forbidden": ProblemKind(403, "You do not have permission for this action"),
    "email_unverified": ProblemKind(403, "A verified email address is required"),
    "account_disabled": ProblemKind(403, "This account is disabled"),
    "not_found": ProblemKind(404, "Not found"),
    "method_not_allowed": ProblemKind(405, "Method not allowed"),
    "invalid_state": ProblemKind(409, "The resource is not in a state that allows this"),
    "capacity_full": ProblemKind(409, "Classroom is full"),
    "duplicate": ProblemKind(409, "This already exists"),
    "idempotency_in_flight": ProblemKind(409, "A request with this key is still in progress"),
    "identity_conflict": ProblemKind(409, "This email belongs to another sign-in"),
    "system_role": ProblemKind(409, "A default role cannot be deleted"),
    "role_assigned": ProblemKind(409, "The role is still assigned"),
    "precondition_failed": ProblemKind(412, "The resource has changed"),
    "payload_too_large": ProblemKind(413, "The request body is too large"),
    "unsupported_media_type": ProblemKind(415, "Unsupported content type"),
    "validation_failed": ProblemKind(422, "The request is not valid"),
    "idempotency_key_reused": ProblemKind(422, "Idempotency-Key was used with another request"),
    "unknown_permission": ProblemKind(422, "The request is not valid"),
    "permission_not_scopable": ProblemKind(422, "The request is not valid"),
    "invalid_reference": ProblemKind(422, "The request is not valid"),
    "precondition_required": ProblemKind(428, "If-Match header is required"),
    "internal_error": ProblemKind(500, "Internal error"),
    "service_unavailable": ProblemKind(503, "Service temporarily unavailable"),
}

# Domain errors whose HTTP status differs from what their code alone would say.
_DOMAIN_CODE: Mapping[type[domain.DomainError], str] = {
    domain.OutOfScope: "not_found",
}

_FIELD_DETAIL: Mapping[str, str] = {
    "missing": "This field is required.",
    "extra_forbidden": "This field is not allowed.",
    "string_too_long": "The value is too long.",
    "string_too_short": "The value is too short.",
    "uuid_parsing": "The value must be a UUID.",
    "uuid_type": "The value must be a UUID.",
    "less_than_equal": "The value is too large.",
    "greater_than_equal": "The value is too small.",
    "literal_error": "The value is not one of the allowed values.",
    "enum": "The value is not one of the allowed values.",
}


class ApiProblem(Exception):
    """A transport-level error raised by the HTTP layer (headers, cursors, body size)."""

    def __init__(
        self, code: str, detail: str | None = None, headers: Mapping[str, str] | None = None
    ) -> None:
        self.code = code
        self.detail = detail
        self.headers = dict(headers or {})
        super().__init__(code)


def problem(
    code: str,
    *,
    detail: str | None = None,
    errors: Sequence[Mapping[str, str]] | None = None,
    headers: Mapping[str, str] | None = None,
    extra: Mapping[str, Any] | None = None,
) -> JSONResponse:
    """The problem+json response for ``code`` (02 C-7)."""
    kind = PROBLEMS[code]
    body: dict[str, Any] = {
        "type": f"https://{_API_HOST.get()}/problems/{code}",
        "title": kind.title,
        "status": kind.status,
        "detail": detail,
        "code": code,
        "request_id": get_correlation_id(),
    }
    if errors is not None:
        body["errors"] = list(errors)
    if extra:
        body.update(extra)
    return JSONResponse(body, status_code=kind.status, headers=headers, media_type=PROBLEM_JSON)


def domain_problem(error: domain.DomainError) -> JSONResponse:
    if isinstance(error, domain.ValidationFailed):
        item = {"pointer": error.pointer, "code": error.field_code, "detail": error.detail or ""}
        code = error.field_code if error.field_code in PROBLEMS else "validation_failed"
        return problem(code, detail=error.detail, errors=[item])
    code = _DOMAIN_CODE.get(type(error), error.code)
    headers: dict[str, str] = {}
    if isinstance(error, domain.IdempotencyInFlight):
        headers["Retry-After"] = str(error.retry_after)
    if isinstance(error, domain.DatabaseUnavailable):
        headers["Retry-After"] = "5"
    return problem(code, detail=error.detail, headers=headers)


def _header_problem(items: Sequence[Mapping[str, Any]]) -> JSONResponse | None:
    """Header rules have their own status: Idempotency-Key 400 (C-9), If-Match 428 (C-9a)."""
    for item in items:
        loc = tuple(str(part).lower() for part in item.get("loc", ()))
        if loc == ("header", "idempotency-key"):
            missing = item.get("type") == "missing"
            return problem("idempotency_key_missing" if missing else "idempotency_key_invalid")
        if loc == ("header", "if-match"):
            return problem("precondition_required")
    return None


def _pointer(loc: Sequence[Any]) -> str:
    """RFC 6901 pointer: body fields relative to the body, like the domain errors; other
    locations keep their prefix (``/query/limit``, ``/path/user_id``)."""
    parts = list(loc[1:] if loc[:1] == ("body",) else loc)
    return "/" + "/".join(str(part).replace("~", "~0").replace("/", "~1") for part in parts)


def validation_problem(error: RequestValidationError) -> JSONResponse:
    items = list(error.errors())
    if any(item.get("type") == "json_invalid" for item in items):
        return problem("malformed_request", detail="The body is not valid JSON.")
    header = _header_problem(items)
    if header is not None:
        return header
    pointers = [
        {
            "pointer": _pointer(item.get("loc", ())),
            "code": str(item.get("type", "invalid")),
            "detail": _FIELD_DETAIL.get(str(item.get("type")), "The value is not valid."),
        }
        for item in items
    ]
    return problem("validation_failed", errors=pointers)


def http_problem(error: StarletteHTTPException) -> JSONResponse:
    code = {
        404: "not_found",
        405: "method_not_allowed",
        413: "payload_too_large",
        415: "unsupported_media_type",
    }.get(error.status_code, "malformed_request")
    return problem(code, headers=error.headers)


def install(app: FastAPI) -> None:
    """Register the handlers; unexpected exceptions are answered by RequestContext."""

    def on_domain(_: Request, error: domain.DomainError) -> JSONResponse:
        return domain_problem(error)

    def on_api(_: Request, error: ApiProblem) -> JSONResponse:
        return problem(error.code, detail=error.detail, headers=error.headers)

    def on_validation(_: Request, error: RequestValidationError) -> JSONResponse:
        return validation_problem(error)

    def on_http(_: Request, error: StarletteHTTPException) -> JSONResponse:
        return http_problem(error)

    # Starlette types handlers as (Request, Exception); each one only receives its own class.
    app.add_exception_handler(domain.DomainError, cast(Any, on_domain))
    app.add_exception_handler(ApiProblem, cast(Any, on_api))
    app.add_exception_handler(RequestValidationError, cast(Any, on_validation))
    app.add_exception_handler(StarletteHTTPException, cast(Any, on_http))

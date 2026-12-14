"""RequestContext and BodyLimit: pure ASGI middlewares, so bodies pass through byte-exact (06 §2.7).

* ``RequestContext`` (outermost): correlation id from a UUID ``X-Request-Id`` or the API Gateway
  request id (02 C-18), one ``http.request`` log line with the route template, status, route
  class and ``duration_ms``, the ``X-Request-Id`` response header, and a 500 problem for any
  unexpected exception (traceback frames only, never the message: it may hold row values).
* ``BodyLimit``: answers 413 before routing when ``Content-Length`` or the streamed bytes exceed
  the route's limit (01 §8.3).
"""

import time
import traceback
import uuid
from collections.abc import Mapping
from typing import Any

from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.errors import api_host_scope, problem
from app.api.router import api_routes, route_class
from app.observability.context import correlation_scope, is_uuid
from app.observability.logging import LOGGER

DEFAULT_BODY_LIMIT = 64 * 1024
BODY_LIMITS: Mapping[tuple[str, str], int] = {
    ("POST", "/v1/stripe/events"): 1024 * 1024,  # thin events are small; headroom for snapshots
}


def _header(scope: Scope, name: bytes) -> str | None:
    for key, value in scope.get("headers", ()):
        if key.lower() == name:
            return str(value.decode("latin-1"))
    return None


def correlation_id_for(scope: Scope) -> str:
    """The client's ``X-Request-Id`` if it is a UUID, else the gateway request id (02 C-18)."""
    client = _header(scope, b"x-request-id")
    if client is not None and is_uuid(client):
        return client.lower()
    event = scope.get("aws.event") or {}
    gateway = event.get("requestContext", {}).get("requestId")
    return str(gateway) if gateway else str(uuid.uuid4())


def _route_template(app: Any, scope: Scope) -> str | None:
    """The matched route's path template, never the concrete path (ids stay out of logs)."""
    path = getattr(scope.get("route"), "path", None)
    if isinstance(path, str):
        return path
    concrete = scope.get("path", "")
    for route in api_routes(getattr(app, "routes", ())):  # the request ended before routing
        if route.path_regex.fullmatch(concrete):
            return route.path
    return None


class RequestContext:
    def __init__(self, app: ASGIApp, router: Any = None) -> None:
        self.app = app
        self.router = router  # the FastAPI app: names the route of a request that ended early

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        correlation_id = correlation_id_for(scope)
        started = time.perf_counter()
        status = 500
        response_started = False

        async def send_with_id(message: Message) -> None:
            nonlocal status, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status = message["status"]
                headers = [h for h in message.get("headers", []) if h[0].lower() != b"x-request-id"]
                headers.append((b"x-request-id", correlation_id.encode("latin-1")))
                message = {**message, "headers": headers}
            await send(message)

        with correlation_scope(correlation_id), api_host_scope(_header(scope, b"host")):
            LOGGER.append_keys(correlation_id=correlation_id)
            try:
                await self.app(scope, receive, send_with_id)
            except Exception as error:
                frames = [
                    f"{frame.filename}:{frame.lineno}:{frame.name}"
                    for frame in traceback.extract_tb(error.__traceback__)
                ]
                LOGGER.error("http.unhandled", error_type=type(error).__name__, frames=frames)
                if response_started:
                    raise
                status = 500
                response = problem("internal_error")
                await response(scope, receive, send_with_id)
            finally:
                method = scope.get("method", "")
                template = _route_template(self.router, scope)
                LOGGER.info(
                    "http.request",
                    method=method,
                    route=template or "unmatched",
                    route_class=route_class(method, template),
                    status=status,
                    duration_ms=round((time.perf_counter() - started) * 1000, 1),
                )
                LOGGER.remove_keys(["correlation_id"])


class BodyTooLarge(HTTPException):
    """An HTTPException, because FastAPI turns any other error raised while it reads the body
    into a 400; this one reaches the 413 handler unchanged."""

    def __init__(self) -> None:
        super().__init__(status_code=413)


class BodyLimit:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = BODY_LIMITS.get((scope["method"], scope["path"]), DEFAULT_BODY_LIMIT)
        declared = _header(scope, b"content-length")
        if declared is not None and (not declared.isdigit() or int(declared) > limit):
            code = "payload_too_large" if declared.isdigit() else "malformed_request"
            await problem(code)(scope, receive, send)
            return
        received = 0
        started = False

        async def counting_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise BodyTooLarge
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, counting_receive, tracking_send)
        except BodyTooLarge:
            if started:
                raise
            await problem("payload_too_large")(scope, receive, send)

"""``ApiGatewayScope``: puts JWT authorizer claims where Mangum puts them in production (07 §2).

The HTTP API validates the token and passes its claims in ``requestContext.authorizer.jwt.claims``;
Mangum copies the whole event to ``scope["aws.event"]``. Tests wrap the app with the same scope, so
``deps.claims()`` reads them the way it does in Lambda.
"""

import uuid
from collections.abc import Mapping
from typing import Any

from starlette.types import ASGIApp, Receive, Scope, Send


def gateway_event(
    claims: Mapping[str, Any] | None, request_id: str | None = None
) -> dict[str, Any]:
    context: dict[str, Any] = {"requestId": request_id or f"gw-{uuid.uuid4().hex[:12]}"}
    if claims is not None:
        context["authorizer"] = {"jwt": {"claims": dict(claims), "scopes": None}}
    return {"version": "2.0", "requestContext": context}


class ApiGatewayScope:
    """An ASGI wrapper; ``claims=None`` is a request through a public route (no authorizer)."""

    def __init__(self, app: ASGIApp, claims: Mapping[str, Any] | None = None) -> None:
        self.app = app
        self.claims = claims

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            scope = {**scope, "aws.event": gateway_event(self.claims)}
        await self.app(scope, receive, send)

"""``create_app()``: routers, middleware, exception handlers, OpenAPI switches (06 §1)."""

from collections.abc import Callable
from typing import Any

from fastapi import Depends, FastAPI
from fastapi.openapi.utils import get_openapi

from app import bootstrap
from app.api import errors
from app.api.deps import reject_unknown_query
from app.api.middleware import BodyLimit, RequestContext
from app.api.routers import health, me
from app.api.routers.admin import rbac, users
from app.api.schemas.common import Problem
from app.services.container import Services
from app.settings import Environment, Settings, get_settings

API_VERSION = "1.0.0"
PROBLEM_REF = {"$ref": "#/components/schemas/Problem"}
PROBLEM_JSON = "application/problem+json"


def _problem_openapi(app: FastAPI) -> Callable[[], dict[str, Any]]:
    """Every 4xx/5xx is ``application/problem+json`` with the Problem schema (02 C-7)."""

    def build() -> dict[str, Any]:
        if app.openapi_schema is not None:
            return app.openapi_schema
        spec = get_openapi(title=app.title, version=app.version, routes=app.routes)
        schemas = spec.setdefault("components", {}).setdefault("schemas", {})
        for name in ("HTTPValidationError", "ValidationError"):
            schemas.pop(name, None)
        found = Problem.model_json_schema(ref_template="#/components/schemas/{model}")
        schemas.update(found.pop("$defs", {}))
        schemas["Problem"] = found
        for operations in spec.get("paths", {}).values():
            for operation in operations.values():
                responses = operation.get("responses", {})
                for status, response in responses.items():
                    if str(status)[0] in "45":
                        response["content"] = {PROBLEM_JSON: {"schema": PROBLEM_REF}}
        app.openapi_schema = spec
        return spec

    return build


def create_app(
    settings: Settings | None = None,
    build_services: Callable[[], Services] | None = None,
) -> FastAPI:
    """Build the FastAPI application. Without arguments it reads the environment (06 §2.5).

    ``build_services`` runs on the first request that needs the Container; tests pass their own.
    """
    settings = settings or get_settings()
    docs_on = settings.environment is not Environment.PROD  # 02 C-15
    app = FastAPI(
        title="Sabeel API",
        version=API_VERSION,
        docs_url="/docs" if docs_on else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs_on else None,
        dependencies=[Depends(reject_unknown_query)],
    )
    app.state.build_services = build_services or (lambda: bootstrap.build_services(settings))
    for module in (health, me, users, rbac):
        app.include_router(module.router)
    errors.install(app)
    app.openapi = _problem_openapi(app)  # type: ignore[method-assign]
    app.add_middleware(BodyLimit)
    app.add_middleware(RequestContext, router=app)  # added last: outermost
    return app

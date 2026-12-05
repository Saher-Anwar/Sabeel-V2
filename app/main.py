"""``create_app()``: routers, middleware, exception handlers, OpenAPI switches (06 §1).

M0 builds the empty application so the entrypoint, the container and the tooling have something to
load. Routes, middleware and error handling arrive in M3.
"""

from fastapi import FastAPI

from app.settings import Environment, Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI application. Without arguments it reads the environment (06 §2.5)."""
    settings = settings or get_settings()
    # 02 C-15: /docs and /openapi.json are off in prod.
    docs_on = settings.environment is not Environment.PROD
    return FastAPI(
        title="Sabeel API",
        version="0.0.0",
        docs_url="/docs" if docs_on else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs_on else None,
    )

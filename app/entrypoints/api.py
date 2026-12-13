"""Lambda handler for the HTTP API and the Stripe event receiver (06 §3).

The app is built at import, so SnapStart snapshots it; the engine and the clients are created
lazily, on the first request that needs them. After a SnapStart restore the pool is disposed
(06 B-R2); the hook module exists only in the Lambda runtime.
"""

from threading import Lock
from typing import Any

from mangum import Mangum
from mangum.adapter import DEFAULT_TEXT_MIME_TYPES
from sqlalchemy import Engine

from app import bootstrap
from app.main import create_app
from app.observability.logging import LOGGER
from app.services.container import Services
from app.settings import get_settings

settings = get_settings()
engines: list[Engine] = []  # the one engine of this process, once built
_lock = Lock()


def build_services() -> Services:
    with _lock:
        if not engines:
            engines.append(bootstrap.database_engine(settings))
        return bootstrap.services_for(engines[0])


def after_restore() -> None:
    """Close the connections the snapshot may still hold; the next checkout reconnects."""
    for engine in engines:
        bootstrap.after_restore(engine)


try:  # pragma: no cover - present only in the Lambda Python runtime
    from snapshot_restore_py import register_after_restore  # type: ignore[import-not-found]

    register_after_restore(after_restore)
except ImportError:
    pass

app = create_app(settings, build_services=build_services)
# problem+json is text too: without it Mangum base64-encodes every error body.
_mangum = Mangum(
    app, lifespan="off", text_mime_types=[*DEFAULT_TEXT_MIME_TYPES, "application/problem+json"]
)


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """One invocation; keys a previous request appended never leak into this one."""
    LOGGER.clear_state()
    return dict(_mangum(event, context))

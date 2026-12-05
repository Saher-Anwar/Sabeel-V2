"""Correlation id carried in a context variable (04 O-2, 06 §2.7)."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_correlation_id: ContextVar[str | None] = ContextVar("correlation_id", default=None)


def get_correlation_id() -> str | None:
    """The correlation id of the current request, message or job run, if one is set."""
    return _correlation_id.get()


def is_uuid(value: str) -> bool:
    """True when ``value`` is a canonical UUID, the only ``X-Request-Id`` a request may bring.

    ``uuid.UUID`` alone also accepts braces, a ``urn:uuid:`` prefix and missing hyphens; the id is
    echoed in a response header and in every log line, so only the canonical text is accepted.
    """
    try:
        return str(uuid.UUID(value)) == value.lower()
    except ValueError, AttributeError, TypeError:
        return False


@contextmanager
def correlation_scope(correlation_id: str) -> Iterator[None]:
    """Set the correlation id for the block, then restore the previous value."""
    token = _correlation_id.set(correlation_id)
    try:
        yield
    finally:
        _correlation_id.reset(token)

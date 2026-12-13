"""Shapes every route shares: problems, pages, RFC 3339 times (02 C-7, C-11, C-13)."""

from datetime import UTC, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, PlainSerializer


def rfc3339(moment: datetime) -> str:
    """UTC with ``Z`` (02 C-13)."""
    return moment.astimezone(UTC).isoformat().replace("+00:00", "Z")


UtcDatetime = Annotated[datetime, PlainSerializer(rfc3339, return_type=str)]


class Strict(BaseModel):
    """Request bodies: unknown fields are refused (422), so nothing is silently ignored."""

    model_config = ConfigDict(extra="forbid")


class FieldError(BaseModel):
    pointer: str
    code: str
    detail: str


class Problem(BaseModel):
    """RFC 9457 problem (02 C-7): ``type`` is ``https://<api-domain>/problems/<code>``."""

    model_config = ConfigDict(extra="allow")

    type: str
    title: str
    status: int
    detail: str | None
    code: str
    request_id: str | None
    errors: list[FieldError] | None = None


class Page[T](BaseModel):
    """A cursor page (02 C-11): ``next_cursor`` is null on the last page."""

    items: list[T]
    next_cursor: str | None

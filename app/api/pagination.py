"""Cursor codec and list parameters (02 C-11).

The cursor is opaque base64url JSON ``{v, keys, q}``; ``q`` hashes the filters and sort, so a
cursor used with other filters answers 400 ``invalid_cursor``. It is not signed: the authorization
filter is in every page's WHERE and all values are bound, so a forged cursor reaches only rows the
caller can already see.
"""

import base64
import binascii
import hashlib
import json
import uuid
from collections.abc import Mapping
from datetime import datetime
from typing import Annotated, Any

from fastapi import Query

from app.api.errors import ApiProblem
from app.domain.types import PageKeys

CURSOR_VERSION = 1
DEFAULT_LIMIT = 25
MAX_LIMIT = 100

LimitQuery = Annotated[
    int, Query(ge=1, le=MAX_LIMIT, description="Page size, at most 100 (02 C-11).")
]
CursorQuery = Annotated[str | None, Query(description="`next_cursor` of the previous page.")]
MAX_CURSOR_LENGTH = 512


def query_hash(filters: Mapping[str, Any], sort: str = "-created_at") -> str:
    """A short hash of the filters and sort the cursor belongs to."""
    canonical = json.dumps({"f": filters, "s": sort}, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()[:16]


def encode_cursor(keys: PageKeys, q: str) -> str:
    created, row_id = keys
    payload = {"v": CURSOR_VERSION, "keys": [created.isoformat(), str(row_id)], "q": q}
    raw = json.dumps(payload, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def decode_cursor(cursor: str | None, q: str) -> PageKeys | None:
    """The keys of ``cursor``; 400 ``invalid_cursor`` for anything this API did not issue."""
    if cursor is None:
        return None
    if len(cursor) > MAX_CURSOR_LENGTH:
        raise ApiProblem("invalid_cursor")
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
        payload = json.loads(raw)
        if payload["v"] != CURSOR_VERSION or payload["q"] != q:
            raise ValueError("other version or filters")
        created_text, id_text = payload["keys"]
        if not isinstance(created_text, str) or not isinstance(id_text, str):
            raise TypeError("keys are strings")
        created = datetime.fromisoformat(created_text)
        if created.tzinfo is None:
            raise ValueError("naive time")
        return created, uuid.UUID(id_text)
    except (binascii.Error, ValueError, KeyError, TypeError) as error:
        raise ApiProblem("invalid_cursor") from error


def next_cursor(keys: PageKeys | None, q: str) -> str | None:
    return None if keys is None else encode_cursor(keys, q)

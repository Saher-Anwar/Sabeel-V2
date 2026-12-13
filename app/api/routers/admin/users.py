"""``/v1/admin/users`` (02 §3.2): ``users.read``."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import ServicesDep
from app.api.pagination import (
    DEFAULT_LIMIT,
    CursorQuery,
    LimitQuery,
    decode_cursor,
    next_cursor,
    query_hash,
)
from app.api.router import guard
from app.api.schemas.common import Page
from app.api.schemas.identity import User
from app.domain.rbac.permissions import Permission

router = APIRouter()
READ = guard(Permission.USERS_READ)


@router.get("/v1/admin/users", operation_id="listUsers", response_model=Page[User], **READ)
def list_users(
    services: ServicesDep,
    q: Annotated[str | None, Query(max_length=100, description="Matches email or name")] = None,
    role_id: uuid.UUID | None = None,
    limit: LimitQuery = DEFAULT_LIMIT,
    cursor: CursorQuery = None,
) -> Page[User]:
    filters = query_hash({"q": q, "role_id": role_id})
    page = services.identity.list_users(
        q=q, role_id=role_id, limit=limit, after=decode_cursor(cursor, filters)
    )
    return Page[User](
        items=[User.of(v) for v in page.items], next_cursor=next_cursor(page.next_after, filters)
    )


@router.get("/v1/admin/users/{user_id}", operation_id="getUser", response_model=User, **READ)
def get_user(user_id: uuid.UUID, services: ServicesDep) -> User:
    return User.of(services.identity.get_user(user_id))

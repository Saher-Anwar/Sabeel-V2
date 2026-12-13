"""``/v1/me``: the caller's own profile and effective grants (02 §3.2, FR-1)."""

from fastapi import APIRouter, Response

from app.api.deps import IfMatchDep, PrincipalDep, ServicesDep, etag
from app.api.router import guard
from app.api.schemas.identity import Me, MePatch
from app.domain.rbac.permissions import Access

router = APIRouter()


@router.get("/v1/me", operation_id="getMe", response_model=Me, **guard(Access.ANY))
def get_me(principal: PrincipalDep, services: ServicesDep, response: Response) -> Me:
    view = services.identity.me(principal)
    response.headers["ETag"] = etag(view.user.version)
    return Me.of_me(view)


@router.patch("/v1/me", operation_id="updateMe", response_model=Me, **guard(Access.ANY))
def update_me(
    body: MePatch,
    expected: IfMatchDep,
    principal: PrincipalDep,
    services: ServicesDep,
    response: Response,
) -> Me:
    """JSON merge patch; needs ``If-Match`` (412 on a stale version, 428 when missing)."""
    changes = body.model_dump(include=body.model_fields_set)
    view = services.identity.update_me(principal, expected, changes)
    response.headers["ETag"] = etag(view.user.version)
    return Me.of_me(view)

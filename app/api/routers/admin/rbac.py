"""Roles, role assignments and the permission list (02 §3.2, FR-11): ``rbac.manage``."""

import uuid
from typing import Any

from fastapi import APIRouter, Response
from fastapi.responses import JSONResponse

from app.api.deps import IdemDep, IdemHeader, IfMatchDep, PrincipalDep, ServicesDep, etag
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
from app.api.schemas.identity import (
    AssignmentCreate,
    AssignmentOut,
    PermissionList,
    PermissionOut,
    RoleCreate,
    RoleOut,
    RolePatch,
)
from app.domain.rbac.permissions import Permission
from app.services._idempotent import IdemRequest, Outcome, request_hash
from app.services.rbac import AssignmentView, RoleInput, RoleView

router = APIRouter()
MANAGE = guard(Permission.RBAC_MANAGE)


def idem_request(header: IdemHeader, body: Any) -> IdemRequest:
    return IdemRequest(header.key, header.method, header.path, request_hash(body))


def created(outcome: Outcome, location: str) -> JSONResponse:
    """201 (or the stored response on a replay) with ``Location`` (02 C-6, C-9)."""
    headers = {"Location": location}
    if outcome.replayed:
        headers["Idempotent-Replayed"] = "true"
    return JSONResponse(outcome.body, status_code=outcome.status, headers=headers)


def render_role(view: RoleView) -> dict[str, Any]:
    return RoleOut.of(view).model_dump(mode="json")


def render_assignment(view: AssignmentView) -> dict[str, Any]:
    return AssignmentOut.of(view).model_dump(mode="json")


@router.get(
    "/v1/admin/permissions",
    operation_id="listPermissions",
    response_model=PermissionList,
    **MANAGE,
)
def list_permissions(services: ServicesDep) -> PermissionList:
    return PermissionList(items=[PermissionOut.of(p) for p in services.rbac.permissions()])


@router.get("/v1/admin/roles", operation_id="listRoles", response_model=Page[RoleOut], **MANAGE)
def list_roles(
    services: ServicesDep, limit: LimitQuery = DEFAULT_LIMIT, cursor: CursorQuery = None
) -> Page[RoleOut]:
    filters = query_hash({})
    page = services.rbac.list_roles(limit=limit, after=decode_cursor(cursor, filters))
    return Page[RoleOut](
        items=[RoleOut.of(v) for v in page.items], next_cursor=next_cursor(page.next_after, filters)
    )


@router.post(
    "/v1/admin/roles",
    operation_id="createRole",
    status_code=201,
    response_model=RoleOut,
    **MANAGE,
)
def create_role(
    body: RoleCreate, idem: IdemDep, principal: PrincipalDep, services: ServicesDep
) -> JSONResponse:
    """422 ``permission_not_scopable`` when a limited role holds a non-``school.*`` permission."""
    data = RoleInput(body.name, body.description, body.permissions, body.program_types)
    outcome = services.rbac.create_role(
        data, idem_request(idem, body.model_dump(mode="json")), principal.user_id, render_role
    )
    return created(outcome, f"/v1/admin/roles/{outcome.body['id']}")


@router.get("/v1/admin/roles/{role_id}", operation_id="getRole", response_model=RoleOut, **MANAGE)
def get_role(role_id: uuid.UUID, services: ServicesDep, response: Response) -> RoleOut:
    view = services.rbac.get_role(role_id)
    response.headers["ETag"] = etag(view.version)
    return RoleOut.of(view)


@router.patch(
    "/v1/admin/roles/{role_id}", operation_id="updateRole", response_model=RoleOut, **MANAGE
)
def update_role(
    role_id: uuid.UUID,
    body: RolePatch,
    expected: IfMatchDep,
    services: ServicesDep,
    response: Response,
) -> RoleOut:
    changes = body.model_dump(include=body.model_fields_set)
    view = services.rbac.update_role(role_id, expected, changes)
    response.headers["ETag"] = etag(view.version)
    return RoleOut.of(view)


@router.delete("/v1/admin/roles/{role_id}", operation_id="deleteRole", status_code=204, **MANAGE)
def delete_role(role_id: uuid.UUID, services: ServicesDep) -> Response:
    """409 ``system_role`` for a default role, 409 ``role_assigned`` while assigned."""
    services.rbac.delete_role(role_id)
    return Response(status_code=204)


@router.get(
    "/v1/admin/role-assignments",
    operation_id="listRoleAssignments",
    response_model=Page[AssignmentOut],
    **MANAGE,
)
def list_assignments(
    services: ServicesDep,
    user_id: uuid.UUID | None = None,
    role_id: uuid.UUID | None = None,
    limit: LimitQuery = DEFAULT_LIMIT,
    cursor: CursorQuery = None,
) -> Page[AssignmentOut]:
    filters = query_hash({"user_id": user_id, "role_id": role_id})
    page = services.rbac.list_assignments(
        user_id=user_id, role_id=role_id, limit=limit, after=decode_cursor(cursor, filters)
    )
    return Page[AssignmentOut](
        items=[AssignmentOut.of(v) for v in page.items],
        next_cursor=next_cursor(page.next_after, filters),
    )


@router.post(
    "/v1/admin/role-assignments",
    operation_id="createRoleAssignment",
    status_code=201,
    response_model=AssignmentOut,
    **MANAGE,
)
def create_assignment(
    body: AssignmentCreate, idem: IdemDep, principal: PrincipalDep, services: ServicesDep
) -> JSONResponse:
    """Grant a role; a Teacher assignment also creates the teacher record (02 §3.2)."""
    outcome = services.rbac.assign(
        body.user_id,
        body.role_id,
        idem_request(idem, body.model_dump(mode="json")),
        principal.user_id,
        render_assignment,
    )
    return created(outcome, f"/v1/admin/role-assignments/{outcome.body['id']}")


@router.delete(
    "/v1/admin/role-assignments/{assignment_id}",
    operation_id="deleteRoleAssignment",
    status_code=204,
    **MANAGE,
)
def delete_assignment(assignment_id: uuid.UUID, services: ServicesDep) -> Response:
    """Revoke; it applies on the user's next request (ADR-08)."""
    services.rbac.revoke(assignment_id)
    return Response(status_code=204)

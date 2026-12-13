"""Users, ``/me`` and RBAC (02 §3.2)."""

import uuid
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, StringConstraints
from pydantic.json_schema import SkipJsonSchema

from app.api.schemas.common import Strict, UtcDatetime
from app.domain.enums import AppUserStatus, ProgramType
from app.domain.rbac.permissions import Grant
from app.services.identity import MeView, UserView
from app.services.rbac import AssignmentView, PermissionView, RoleView

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


def _not_null[T](value: T | None) -> T:
    if value is None:
        raise ValueError("may not be null")
    return value


class User(BaseModel):
    id: uuid.UUID
    email: str | None
    phone_e164: str | None
    first_name: str | None
    last_name: str | None
    email_locale: Literal["en", "ar"]
    status: AppUserStatus
    created_at: UtcDatetime
    updated_at: UtcDatetime

    @classmethod
    def of(cls, view: UserView) -> User:
        return cls(
            id=view.id,
            email=view.email,
            phone_e164=view.phone_e164,
            first_name=view.first_name,
            last_name=view.last_name,
            email_locale="ar" if view.email_locale == "ar" else "en",
            status=view.status,
            created_at=view.created_at,
            updated_at=view.updated_at,
        )


class GrantOut(BaseModel):
    """One permission the caller holds; ``program_types`` null means every type (08 P2-42)."""

    permission: str
    program_types: list[ProgramType] | None

    @classmethod
    def of(cls, grant: Grant) -> GrantOut:
        types = None if grant.program_types is None else sorted(grant.program_types)
        return cls(permission=grant.permission.value, program_types=types)


class Me(User):
    grants: list[GrantOut]

    @classmethod
    def of_me(cls, view: MeView) -> Me:
        return cls(**User.of(view.user).model_dump(), grants=[GrantOut.of(g) for g in view.grants])


class MePatch(Strict):
    """JSON merge patch of the own profile; roles are never written here (02 §3.2, API-2)."""

    first_name: Name | None = None
    last_name: Name | None = None
    email_locale: Annotated[
        Literal["en", "ar"] | SkipJsonSchema[None], AfterValidator(_not_null)
    ] = None


class PermissionOut(BaseModel):
    permission: str
    description: str
    scopable: bool = Field(description="May a role limited to program types hold it (school.*)")

    @classmethod
    def of(cls, view: PermissionView) -> PermissionOut:
        return cls(
            permission=view.permission.value, description=view.description, scopable=view.scopable
        )


class PermissionList(BaseModel):
    items: list[PermissionOut]


PermissionKey = Annotated[str, StringConstraints(pattern=r"^[a-z_]+(\.[a-z_]+)?$", max_length=64)]
RoleName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Description = Annotated[str, StringConstraints(max_length=500)]


class RoleOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    is_system: bool
    permissions: list[str]
    program_types: list[ProgramType]
    created_at: UtcDatetime
    updated_at: UtcDatetime

    @classmethod
    def of(cls, view: RoleView) -> RoleOut:
        return cls(
            id=view.id,
            name=view.name,
            description=view.description,
            is_system=view.is_system,
            permissions=view.permissions,
            program_types=[ProgramType(t) for t in view.program_types],
            created_at=view.created_at,
            updated_at=view.updated_at,
        )


class RoleCreate(Strict):
    name: RoleName
    description: Description | None = None
    permissions: list[PermissionKey] = Field(max_length=32)
    program_types: list[ProgramType] = Field(
        default_factory=list, max_length=4, description="Empty = every program type (08 P2-42)."
    )


class RolePatch(Strict):
    """Absent fields stay; ``null`` is refused except for ``description`` (02 C-5)."""

    name: Annotated[RoleName | SkipJsonSchema[None], AfterValidator(_not_null)] = None
    description: Description | None = None
    permissions: Annotated[
        Annotated[list[PermissionKey], Field(max_length=32)] | SkipJsonSchema[None],
        AfterValidator(_not_null),
    ] = None
    program_types: Annotated[
        Annotated[list[ProgramType], Field(max_length=4)] | SkipJsonSchema[None],
        AfterValidator(_not_null),
    ] = None


class AssignmentOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    role_id: uuid.UUID
    granted_by: uuid.UUID | None
    granted_at: UtcDatetime

    @classmethod
    def of(cls, view: AssignmentView) -> AssignmentOut:
        return cls(
            id=view.id,
            user_id=view.user_id,
            role_id=view.role_id,
            granted_by=view.granted_by,
            granted_at=view.granted_at,
        )


class AssignmentCreate(Strict):
    user_id: uuid.UUID
    role_id: uuid.UUID

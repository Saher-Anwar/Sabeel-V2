"""RBAC use cases (02 §3.2, FR-11): roles from code-defined permissions, assignments, permissions.

Only callers with ``rbac.manage`` reach these (the routes guard them). A role limited to program
types holds only ``school.*`` permissions (08 P2-42). A Teacher assignment creates the teacher
record and a revocation deactivates it (02 §3.2, 05 ``teacher``).
"""

import uuid
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.db.models import Role, RoleAssignment
from app.db.uow import Transaction, UnitOfWork
from app.domain.enums import ProgramType
from app.domain.errors import (
    Duplicate,
    NotFound,
    PreconditionFailed,
    RoleAssigned,
    SystemRole,
    ValidationFailed,
)
from app.domain.ports import Clock
from app.domain.rbac.permissions import (
    DESCRIPTIONS,
    TEACHER_ROLE,
    Permission,
    check_scopable,
    parse_permissions,
)
from app.domain.types import Page, PageKeys, school_date
from app.repositories import identity as users
from app.repositories import rbac
from app.services._idempotent import IdemRequest, Outcome, run_idempotent

ROLE_FIELDS = frozenset({"name", "description", "permissions", "program_types"})


@dataclass(frozen=True)
class PermissionView:
    permission: Permission
    description: str
    scopable: bool


@dataclass(frozen=True)
class RoleView:
    id: uuid.UUID
    name: str
    description: str | None
    is_system: bool
    permissions: list[str]
    program_types: list[str]
    created_at: datetime
    updated_at: datetime
    version: int


@dataclass(frozen=True)
class AssignmentView:
    id: uuid.UUID
    user_id: uuid.UUID
    role_id: uuid.UUID
    granted_by: uuid.UUID | None
    granted_at: datetime

    @classmethod
    def of(cls, row: RoleAssignment) -> AssignmentView:
        return cls(row.id, row.app_user_id, row.role_id, row.granted_by, row.granted_at)


@dataclass(frozen=True)
class RoleInput:
    name: str
    description: str | None
    permissions: list[str]
    program_types: list[ProgramType]


def _views(tx: Transaction, roles: Collection[Role]) -> list[RoleView]:
    permissions, types = rbac.role_details(tx.session, [role.id for role in roles])
    return [
        RoleView(
            id=role.id,
            name=role.name,
            description=role.description,
            is_system=role.is_system,
            permissions=sorted(p.value for p in permissions[role.id]),
            program_types=sorted(t.value for t in types[role.id]),
            created_at=role.created_at,
            updated_at=role.updated_at,
            version=role.version,
        )
        for role in roles
    ]


def _is_teacher(role: Role) -> bool:
    return role.is_system and role.name.lower() == TEACHER_ROLE.lower()


class RbacService:
    def __init__(self, uow: UnitOfWork, clock: Clock) -> None:
        self._uow = uow
        self._clock = clock

    @staticmethod
    def permissions() -> list[PermissionView]:
        return [PermissionView(p, DESCRIPTIONS[p], p.scopable) for p in Permission]

    # -- roles -----------------------------------------------------------------------------------

    def list_roles(self, *, limit: int, after: PageKeys | None) -> Page[RoleView]:
        with self._uow.read() as tx:
            rows, next_after = rbac.role_page(tx.session, limit=limit, after=after)
            return Page(_views(tx, rows), next_after)

    def get_role(self, role_id: uuid.UUID) -> RoleView:
        with self._uow.read() as tx:
            role = rbac.get_role(tx.session, role_id)
            if role is None:
                raise NotFound
            return _views(tx, [role])[0]

    def create_role(
        self,
        data: RoleInput,
        idem: IdemRequest,
        actor: uuid.UUID,
        render: Callable[[RoleView], Any],
    ) -> Outcome:
        """201 with the role; ``render`` gives the JSON body that a replay returns."""
        permissions = parse_permissions(data.permissions)
        check_scopable(permissions, data.program_types)

        def command(tx: Transaction) -> tuple[int, Any]:
            if rbac.role_name_taken(tx.session, data.name):
                raise Duplicate("A role with this name exists.")
            role = rbac.add_role(
                tx.session,
                Role(
                    id=uuid.uuid7(), name=data.name, description=data.description, created_by=actor
                ),
            )
            rbac.set_permissions(tx.session, role.id, permissions)
            rbac.set_program_types(tx.session, role.id, data.program_types)
            return 201, render(_views(tx, [role])[0])

        return run_idempotent(self._uow, self._clock, idem, actor, command)

    def update_role(
        self, role_id: uuid.UUID, expected_version: int | None, changes: Mapping[str, Any]
    ) -> RoleView:
        unknown = set(changes) - ROLE_FIELDS
        if unknown:
            raise ValueError(f"not role fields: {sorted(unknown)}")
        with self._uow.transaction() as tx:
            role = rbac.get_role(tx.session, role_id, for_update=True)
            if role is None:
                raise NotFound
            if expected_version is None or role.version != expected_version:
                raise PreconditionFailed
            current = _views(tx, [role])[0]
            permissions = parse_permissions(changes.get("permissions", current.permissions))
            types = [ProgramType(t) for t in changes.get("program_types", current.program_types)]
            check_scopable(permissions, types)
            if "name" in changes:
                if rbac.role_name_taken(tx.session, changes["name"], other_than=role.id):
                    raise Duplicate("A role with this name exists.")
                role.name = changes["name"]
            if "description" in changes:
                role.description = changes["description"]
            rbac.set_permissions(tx.session, role.id, permissions)
            rbac.set_program_types(tx.session, role.id, types)
            rbac.bump_version(tx.session, role)  # the ETag moves when only the lists change
            return _views(tx, [role])[0]

    def delete_role(self, role_id: uuid.UUID) -> None:
        with self._uow.transaction() as tx:
            role = rbac.get_role(tx.session, role_id, for_update=True)
            if role is None:
                raise NotFound
            if role.is_system:
                raise SystemRole
            if rbac.role_is_assigned(tx.session, role.id):
                raise RoleAssigned
            rbac.delete_role(tx.session, role)

    # -- assignments ------------------------------------------------------------------------------

    def list_assignments(
        self,
        *,
        user_id: uuid.UUID | None,
        role_id: uuid.UUID | None,
        limit: int,
        after: PageKeys | None,
    ) -> Page[AssignmentView]:
        with self._uow.read() as tx:
            rows, next_after = rbac.assignment_page(
                tx.session, user_id=user_id, role_id=role_id, limit=limit, after=after
            )
            return Page([AssignmentView.of(row) for row in rows], next_after)

    def assign(
        self,
        user_id: uuid.UUID,
        role_id: uuid.UUID,
        idem: IdemRequest,
        actor: uuid.UUID,
        render: Callable[[AssignmentView], Any],
    ) -> Outcome:
        def command(tx: Transaction) -> tuple[int, Any]:
            if users.by_id(tx.session, user_id) is None:
                raise ValidationFailed("/user_id", "invalid_reference", "No such user.")
            role = rbac.get_role(tx.session, role_id, for_key_share=True)  # no delete_role race
            if role is None:
                raise ValidationFailed("/role_id", "invalid_reference", "No such role.")
            row = rbac.add_assignment(tx.session, user_id, role_id, granted_by=actor)
            if row is None:
                raise Duplicate("The user already has this role.")
            if _is_teacher(role):
                rbac.activate_teacher(tx.session, user_id, school_date(self._clock.now()))
            return 201, render(AssignmentView.of(row))

        return run_idempotent(self._uow, self._clock, idem, actor, command)

    def revoke(self, assignment_id: uuid.UUID) -> None:
        """Takes effect on the caller's next request: grants are read on every request (ADR-08)."""
        with self._uow.transaction() as tx:
            row = rbac.get_assignment(tx.session, assignment_id)
            if row is None:
                raise NotFound
            role = rbac.get_role(tx.session, row.role_id)
            rbac.delete_assignment(tx.session, row)
            if role is not None and _is_teacher(role):
                rbac.deactivate_teacher(tx.session, row.app_user_id)

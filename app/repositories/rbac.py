"""Roles, their permissions and program types, assignments, and the grants of one user (02 §2)."""

import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import date

from sqlalchemy import delete, exists, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.db.models import Role, RoleAssignment, RolePermission, RoleProgramScope, Teacher
from app.db.roles import OWNER
from app.domain.enums import ProgramType
from app.domain.rbac.permissions import Permission, RoleGrant
from app.repositories.pagination import Keys, keyset_page


def role_grants(session: Session, user_id: uuid.UUID) -> list[RoleGrant]:
    """What each role assigned to ``user_id`` contributes; one query per table, no N+1."""
    role_ids = list(
        session.scalars(select(RoleAssignment.role_id).where(RoleAssignment.app_user_id == user_id))
    )
    if not role_ids:
        return []
    permissions, types = role_details(session, role_ids)
    return [RoleGrant(frozenset(permissions[r]), frozenset(types[r])) for r in role_ids]


def role_details(
    session: Session, role_ids: Sequence[uuid.UUID]
) -> tuple[dict[uuid.UUID, set[Permission]], dict[uuid.UUID, set[ProgramType]]]:
    """Permissions and program types of several roles, keyed by role id."""
    permissions: dict[uuid.UUID, set[Permission]] = defaultdict(set)
    for role_id, permission in session.execute(
        select(RolePermission.role_id, RolePermission.permission).where(
            RolePermission.role_id.in_(role_ids)
        )
    ):
        if permission in Permission:  # a key removed from the code grants nothing
            permissions[role_id].add(Permission(permission))
    types: dict[uuid.UUID, set[ProgramType]] = defaultdict(set)
    for role_id, program_type in session.execute(
        select(RoleProgramScope.role_id, RoleProgramScope.program_type).where(
            RoleProgramScope.role_id.in_(role_ids)
        )
    ):
        types[role_id].add(program_type)
    return permissions, types


def get_role(
    session: Session, role_id: uuid.UUID, *, for_update: bool = False, for_key_share: bool = False
) -> Role | None:
    """``for_key_share`` keeps the role from being deleted until commit (an assignment's FK)."""
    statement = select(Role).where(Role.id == role_id)
    if for_update:
        statement = statement.with_for_update()
    elif for_key_share:
        statement = statement.with_for_update(read=True, key_share=True)
    return session.scalars(statement).one_or_none()


def role_name_taken(session: Session, name: str, other_than: uuid.UUID | None = None) -> bool:
    """Whether another role has ``name`` (case-insensitive). Locks the name until commit, so two
    transactions that claim the same name run one after the other and the second sees the first."""
    session.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended("role-name:" + name.lower(), 0)))
    )
    condition = func.lower(Role.name) == name.lower()
    if other_than is not None:
        condition = condition & (Role.id != other_than)
    return bool(session.scalar(select(exists().where(condition))))


def add_role(session: Session, role: Role) -> Role:
    session.add(role)
    session.flush()
    return role


def set_permissions(
    session: Session, role_id: uuid.UUID, permissions: Iterable[Permission]
) -> None:
    session.execute(delete(RolePermission).where(RolePermission.role_id == role_id))
    rows = [{"role_id": role_id, "permission": p.value} for p in sorted(permissions)]
    if rows:
        session.execute(insert(RolePermission), rows)


def set_program_types(session: Session, role_id: uuid.UUID, types: Iterable[ProgramType]) -> None:
    session.execute(delete(RoleProgramScope).where(RoleProgramScope.role_id == role_id))
    rows = [
        {"role_id": role_id, "program_type": t} for t in sorted(set(types))
    ]  # a repeat is one row
    if rows:
        session.execute(insert(RoleProgramScope), rows)


def bump_version(session: Session, role: Role) -> None:
    """Force an UPDATE of the role row, so its version (the ETag) moves with its child rows."""
    flag_modified(role, "name")
    session.flush()


def role_is_assigned(session: Session, role_id: uuid.UUID) -> bool:
    return bool(session.scalar(select(exists().where(RoleAssignment.role_id == role_id))))


def delete_role(session: Session, role: Role) -> None:
    session.delete(role)
    session.flush()


def role_page(
    session: Session, *, limit: int, after: Keys | None
) -> tuple[Sequence[Role], Keys | None]:
    return keyset_page(session, select(Role), Role.created_at, Role.id, limit=limit, after=after)


# --- assignments -------------------------------------------------------------------------------


def get_assignment(session: Session, assignment_id: uuid.UUID) -> RoleAssignment | None:
    return session.get(RoleAssignment, assignment_id)


def add_assignment(
    session: Session, user_id: uuid.UUID, role_id: uuid.UUID, granted_by: uuid.UUID | None
) -> RoleAssignment | None:
    """``None`` when the user already has the role (``uq_role_assignment``)."""
    statement = (
        insert(RoleAssignment)
        .values(id=uuid.uuid7(), app_user_id=user_id, role_id=role_id, granted_by=granted_by)
        .on_conflict_do_nothing(constraint="uq_role_assignment")
        .returning(RoleAssignment.id)
    )
    new_id = session.execute(statement).scalar_one_or_none()
    return None if new_id is None else get_assignment(session, new_id)


def delete_assignment(session: Session, assignment: RoleAssignment) -> None:
    session.delete(assignment)
    session.flush()


def assignment_page(
    session: Session,
    *,
    user_id: uuid.UUID | None,
    role_id: uuid.UUID | None,
    limit: int,
    after: Keys | None,
) -> tuple[Sequence[RoleAssignment], Keys | None]:
    statement = select(RoleAssignment)
    if user_id is not None:
        statement = statement.where(RoleAssignment.app_user_id == user_id)
    if role_id is not None:
        statement = statement.where(RoleAssignment.role_id == role_id)
    return keyset_page(
        session, statement, RoleAssignment.granted_at, RoleAssignment.id, limit=limit, after=after
    )


def act_as_owner(session: Session) -> None:
    """``app_migrator`` writes data only as ``app_owner`` (``migrate``'s first Admin, CR-7)."""
    session.execute(text(f"SET LOCAL ROLE {OWNER}"))


def system_role(session: Session, name: str) -> Role | None:
    return session.scalars(
        select(Role).where(Role.is_system, func.lower(Role.name) == name.lower())
    ).one_or_none()


def anyone_holds(session: Session, permission: Permission) -> bool:
    statement = select(
        exists().where(
            RoleAssignment.role_id == RolePermission.role_id,
            RolePermission.permission == permission.value,
        )
    )
    return bool(session.scalar(statement))


# --- the teacher record (02 §3.2: a Teacher assignment also creates it) -------------------------


def activate_teacher(session: Session, user_id: uuid.UUID, today: date) -> None:
    statement = (
        insert(Teacher)
        .values(id=uuid.uuid7(), app_user_id=user_id, is_active=True, joined_on=today)
        .on_conflict_do_update(constraint="uq_teacher_user", set_={"is_active": True})
    )
    session.execute(statement)


def deactivate_teacher(session: Session, user_id: uuid.UUID) -> None:
    teacher = session.scalars(select(Teacher).where(Teacher.app_user_id == user_id)).one_or_none()
    if teacher is not None:
        teacher.is_active = False
        session.flush()

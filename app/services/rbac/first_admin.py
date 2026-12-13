"""The first Admin (CR-7 §2.2): ``migrate`` assigns Admin to one named user while nobody holds
``rbac.manage``. Runs as ``app_migrator`` acting as ``app_owner``; the email is never logged."""

from enum import StrEnum

from app.db.uow import UnitOfWork
from app.domain.rbac.permissions import ADMIN_ROLE, Permission
from app.repositories import identity as users
from app.repositories import rbac
from app.services.identity import normalise_email


class FirstAdmin(StrEnum):
    ASSIGNED = "assigned"
    ADMIN_EXISTS = "admin_exists"
    USER_NOT_FOUND = "user_not_found"


class AdminRoleMissingError(RuntimeError):
    def __init__(self) -> None:
        super().__init__("the system role Admin is missing (migration 0002)")


def assign_first_admin(uow: UnitOfWork, email: str) -> FirstAdmin:
    with uow.transaction() as tx:
        rbac.act_as_owner(tx.session)
        if rbac.anyone_holds(tx.session, Permission.RBAC_MANAGE):
            return FirstAdmin.ADMIN_EXISTS
        user = users.by_email(tx.session, normalise_email(email) or "")
        if user is None:
            return FirstAdmin.USER_NOT_FOUND  # the user signs in once first (JIT creates the row)
        role = rbac.system_role(tx.session, ADMIN_ROLE)
        if role is None:
            raise AdminRoleMissingError
        rbac.add_assignment(tx.session, user.id, role.id, granted_by=None)
        return FirstAdmin.ASSIGNED

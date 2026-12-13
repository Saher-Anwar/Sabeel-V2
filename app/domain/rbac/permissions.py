"""The code-defined permissions of 02 §2 and the route-level access words.

``self`` and ``any`` are not stored: every active signed-in user holds them (CR-7 §2.2). A role
holds only the 16 :class:`Permission` values; a role limited to program types holds only the
``school.*`` ones (08 P2-42).
"""

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from enum import StrEnum

from app.domain.enums import ProgramType
from app.domain.errors import ValidationFailed


class Permission(StrEnum):
    SCHOOL_READ = "school.read"
    SCHOOL_MEDICAL = "school.medical"
    SCHOOL_SETUP = "school.setup"
    SCHOOL_ENROLMENT = "school.enrolment"
    SCHOOL_AID = "school.aid"
    SCHOOL_FINANCE = "school.finance"
    SCHOOL_ATTENDANCE = "school.attendance"
    CATALOG_MANAGE = "catalog.manage"
    CONTENT_MANAGE = "content.manage"
    MEMBERSHIP_REVIEW = "membership.review"
    USERS_READ = "users.read"
    RBAC_MANAGE = "rbac.manage"
    STRIPE_ACCOUNT_MANAGE = "stripe_account.manage"
    NOTIFICATIONS_MANAGE = "notifications.manage"
    AUDIT_READ = "audit.read"
    OPS_ALERTS_READ = "ops_alerts.read"

    @property
    def scopable(self) -> bool:
        """True for the ``school.*`` permissions, the only ones a program-limited role may hold."""
        return self.value.startswith("school.")


class Access(StrEnum):
    """Route-level access that is not a stored permission (02 §2)."""

    PUBLIC = "public"
    ANY = "any"
    SELF = "self"


# Names of two default roles the code relies on (CR-7 §2.2, 02 §3.2).
ADMIN_ROLE = "Admin"
TEACHER_ROLE = "Teacher"

DESCRIPTIONS: dict[Permission, str] = {
    Permission.SCHOOL_READ: "Read school records; never medical notes",
    Permission.SCHOOL_MEDICAL: "See medical notes in student responses",
    Permission.SCHOOL_SETUP: "Programs, terms, schedules, classrooms, discounts, school settings",
    Permission.SCHOOL_ENROLMENT: "Application decisions, enrollments, waitlist, book-fee exemption",
    Permission.SCHOOL_AID: "Financial aid review and decisions",
    Permission.SCHOOL_FINANCE: "Book fees, cancellations, payment statuses",
    Permission.SCHOOL_ATTENDANCE: "Conducted classes and attendance",
    Permission.CATALOG_MANAGE: "Products, categories, partners, membership product",
    Permission.CONTENT_MANAGE: "Announcements, references, polls, Ramadan",
    Permission.MEMBERSHIP_REVIEW: "Membership applications and cancellation requests",
    Permission.USERS_READ: "List and read users",
    Permission.RBAC_MANAGE: "Roles and role assignments",
    Permission.STRIPE_ACCOUNT_MANAGE: "Stripe account registry and rejected events",
    Permission.NOTIFICATIONS_MANAGE: "Failed notifications and payment alert lists",
    Permission.AUDIT_READ: "Audit trail",
    Permission.OPS_ALERTS_READ: "Ops alarms in the portal",
}


@dataclass(frozen=True)
class Grant:
    """One permission as a user holds it. ``program_types`` is ``None`` when unlimited."""

    permission: Permission
    program_types: frozenset[ProgramType] | None

    def covers(self, program_type: ProgramType) -> bool:
        return self.program_types is None or program_type in self.program_types


@dataclass(frozen=True)
class RoleGrant:
    """What one assigned role contributes: its permissions and its program types (empty = all)."""

    permissions: frozenset[Permission]
    program_types: frozenset[ProgramType]


def union(roles: Iterable[RoleGrant]) -> dict[Permission, Grant]:
    """Grants from several roles add up (02 §2): an unlimited role wins, limits are unioned."""
    limits: dict[Permission, frozenset[ProgramType] | None] = {}
    for role in roles:
        for permission in role.permissions:
            if not role.program_types or limits.get(permission, frozenset()) is None:
                limits[permission] = None
                continue
            current = limits.get(permission) or frozenset()
            limits[permission] = current | role.program_types
    return {permission: Grant(permission, types) for permission, types in limits.items()}


def parse_permissions(values: Collection[str], pointer: str = "/permissions") -> set[Permission]:
    """Code-defined keys only (05 ``role_permission.permission``)."""
    known = {p.value for p in Permission}
    for index, value in enumerate(values):
        if value not in known:
            raise ValidationFailed(
                f"{pointer}/{index}", "unknown_permission", "Not a defined permission."
            )
    return {Permission(value) for value in values}


def check_scopable(
    permissions: Collection[Permission], program_types: Collection[ProgramType]
) -> None:
    """A role limited to program types holds only ``school.*`` permissions (08 P2-42)."""
    if not program_types:
        return
    for permission in sorted(permissions):
        if not permission.scopable:
            raise ValidationFailed(
                "/permissions",
                "permission_not_scopable",
                "A role limited to program types may hold only school permissions.",
            )

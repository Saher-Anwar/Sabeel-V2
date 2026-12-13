"""The five default roles of 02 §2 with ``is_system = true`` (CR-7 §2.2).

Data is written out here, not imported from the app: a migration must not change when the code
does. A role whose name already exists (case-insensitive) is left alone, so an edited default is
never overwritten. Later changes to the defaults are new migrations. Forward-only (05 §7).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ALL = (
    "school.read",
    "school.medical",
    "school.setup",
    "school.enrolment",
    "school.aid",
    "school.finance",
    "school.attendance",
    "catalog.manage",
    "content.manage",
    "membership.review",
    "users.read",
    "rbac.manage",
    "stripe_account.manage",
    "notifications.manage",
    "audit.read",
    "ops_alerts.read",
)

DEFAULT_ROLES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("Admin", "Every permission.", ALL),
    (
        "SchoolAdmin",
        "Runs the school: setup, enrolment, aid, finance, attendance and medical notes.",
        (
            "school.read",
            "school.medical",
            "school.setup",
            "school.enrolment",
            "school.aid",
            "school.finance",
            "school.attendance",
            "ops_alerts.read",
        ),
    ),
    ("Accounting", "School finance and aid.", ("school.read", "school.aid", "school.finance")),
    ("Committee", "Content and membership review.", ("content.manage", "membership.review")),
    (
        "Teacher",
        "Attendance and medical notes of the teacher's classrooms.",
        ("school.read", "school.medical", "school.attendance"),
    ),
)

INSERT_ROLE = sa.text(
    "INSERT INTO app.role (id, name, description, is_system) "
    "SELECT uuidv7(), CAST(:name AS varchar), :description, true "
    "WHERE NOT EXISTS (SELECT 1 FROM app.role WHERE lower(name) = lower(CAST(:name AS varchar))) "
    "RETURNING id"
)
INSERT_PERMISSION = sa.text(
    "INSERT INTO app.role_permission (role_id, permission) VALUES (:role_id, :permission)"
)


def upgrade() -> None:
    bind = op.get_bind()
    for name, description, permissions in DEFAULT_ROLES:
        role_id = bind.execute(INSERT_ROLE, {"name": name, "description": description}).scalar()
        if role_id is None:
            continue  # the name exists: never overwrite an edited role
        bind.execute(
            INSERT_PERMISSION, [{"role_id": role_id, "permission": p} for p in permissions]
        )


def downgrade() -> None:
    raise NotImplementedError("forward-only: expand, deploy, then contract (05 §7, DM-33)")

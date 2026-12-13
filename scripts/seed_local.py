"""Synthetic seed data for a local or test database (CR-6 §2.4, 06 §1).

    python -m scripts.seed_local --dsn "host=localhost user=sabeel password=… dbname=sabeel"

Built with the test factories (07 §2): no real PII, test-mode Stripe ids only. It covers the
tables M2 and M3 use; each later milestone adds its tables' rows here. Run twice, it changes
nothing (the marker user ``seed-admin@example.test`` exists). Local and CI only.
"""

import argparse
import os
import sys
import uuid
from datetime import date

import psycopg
from app.db.models import AppUser, Role, RoleAssignment, Teacher
from app.domain.enums import StripeAccountPurpose, StripeAccountStatus
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from tests.factories import make_stripe_account, make_user

ALLOWED_ENVIRONMENTS = ("local", "ci")
MARKER = "seed-admin@example.test"
JOINED_ON = date(2026, 9, 1)
# One user per default role (02 §2), plus a parent with no role.
PEOPLE: tuple[tuple[str, str | None, str], ...] = (
    (MARKER, "Admin", "Amal"),
    ("seed-schooladmin@example.test", "SchoolAdmin", "Bilal"),
    ("seed-accounting@example.test", "Accounting", "Dalia"),
    ("seed-committee@example.test", "Committee", "Faris"),
    ("seed-teacher@example.test", "Teacher", "Hana"),
    ("seed-parent@example.test", None, "Karim"),
)


def seed(session: Session) -> bool:
    """Add the rows; ``False`` when the database is already seeded."""
    if session.scalar(select(AppUser.id).where(AppUser.email == MARKER)) is not None:
        return False
    roles = {role.name: role.id for role in session.scalars(select(Role).where(Role.is_system))}
    for email, role, first_name in PEOPLE:
        user = make_user(
            session, email=email, first_name=first_name, last_name="Seed", cognito_sub=uuid.uuid4()
        )
        if role is not None:
            session.add(RoleAssignment(app_user_id=user.id, role_id=roles[role]))
        if role == "Teacher":
            session.add(Teacher(app_user_id=user.id, joined_on=JOINED_ON))
    for purpose in StripeAccountPurpose:
        make_stripe_account(session, purpose, status=StripeAccountStatus.ACTIVE)
    session.flush()
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dsn", required=True, help="libpq DSN of the database to seed")
    args = parser.parse_args(argv)
    environment = os.environ.get("SABEEL_ENVIRONMENT", "local")
    if environment not in ALLOWED_ENVIRONMENTS:
        sys.stderr.write(f"seed_local: only for local or ci, not {environment!r}\n")
        return 2
    engine = create_engine("postgresql+psycopg://", creator=lambda: psycopg.connect(args.dsn))
    try:
        with Session(engine) as session, session.begin():
            added = seed(session)
    finally:
        engine.dispose()
    print("seed_local: seeded" if added else "seed_local: already seeded")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""``app_user`` queries: the JIT identity (CR-7 §2.1) and the user list (02 §3.2)."""

import uuid
from collections.abc import Sequence

from sqlalchemy import exists, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models import AppUser, RoleAssignment
from app.repositories.pagination import Keys, keyset_page


def by_id(session: Session, user_id: uuid.UUID, *, for_update: bool = False) -> AppUser | None:
    statement = select(AppUser).where(AppUser.id == user_id)
    if for_update:
        statement = statement.with_for_update()
    return session.scalars(statement).one_or_none()


def by_sub(session: Session, sub: uuid.UUID) -> AppUser | None:
    return session.scalars(select(AppUser).where(AppUser.cognito_sub == sub)).one_or_none()


def by_email(session: Session, email: str) -> AppUser | None:
    return session.scalars(select(AppUser).where(AppUser.email == email)).one_or_none()


def insert_jit(session: Session, sub: uuid.UUID, email: str) -> AppUser | None:
    """INSERT unless any unique key (sub, email) is taken; ``None`` when another row won.

    A concurrent first call of the same user waits on the unique index and then inserts nothing.
    """
    statement = (
        insert(AppUser)
        .values(id=uuid.uuid7(), cognito_sub=sub, email=email)
        .on_conflict_do_nothing()
        .returning(AppUser.id)
    )
    new_id = session.execute(statement).scalar_one_or_none()
    return None if new_id is None else by_id(session, new_id)


def email_taken(session: Session, email: str, other_than: uuid.UUID) -> bool:
    statement = select(exists().where(AppUser.email == email, AppUser.id != other_than))
    return bool(session.scalar(statement))


def _like(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def page(
    session: Session,
    *,
    q: str | None,
    role_id: uuid.UUID | None,
    limit: int,
    after: Keys | None,
) -> tuple[Sequence[AppUser], Keys | None]:
    """Users, newest first; ``q`` matches email or name (02 C-12: only this list has ``q``)."""
    statement = select(AppUser)
    if q:
        pattern = _like(q.lower())
        statement = statement.where(
            or_(
                AppUser.email.ilike(pattern, escape="\\"),
                AppUser.first_name.ilike(pattern, escape="\\"),
                AppUser.last_name.ilike(pattern, escape="\\"),
            )
        )
    if role_id is not None:
        statement = statement.where(
            exists().where(
                RoleAssignment.app_user_id == AppUser.id, RoleAssignment.role_id == role_id
            )
        )
    return keyset_page(session, statement, AppUser.created_at, AppUser.id, limit=limit, after=after)

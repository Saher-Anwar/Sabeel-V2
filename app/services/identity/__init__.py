"""Identity use cases: the JIT principal (CR-7 §2.1), ``/me`` and the user list (02 §3.2)."""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.db.models import AppUser
from app.db.uow import Transaction, UnitOfWork
from app.domain.enums import AppUserStatus
from app.domain.errors import (
    AccountDisabled,
    EmailUnverified,
    IdentityConflict,
    NotFound,
    PreconditionFailed,
)
from app.domain.rbac.permissions import Grant, union
from app.domain.rbac.principal import Principal
from app.domain.types import Page, PageKeys
from app.repositories import identity as users
from app.repositories import rbac

PROFILE_FIELDS = frozenset({"first_name", "last_name", "email_locale"})


@dataclass(frozen=True)
class UserView:
    id: uuid.UUID
    email: str | None
    phone_e164: str | None
    first_name: str | None
    last_name: str | None
    email_locale: str
    status: AppUserStatus
    created_at: datetime
    updated_at: datetime
    version: int

    @classmethod
    def of(cls, user: AppUser) -> UserView:
        return cls(
            id=user.id,
            email=user.email,
            phone_e164=user.phone_e164,
            first_name=user.first_name,
            last_name=user.last_name,
            email_locale=user.email_locale,
            status=user.status,
            created_at=user.created_at,
            updated_at=user.updated_at,
            version=user.version,
        )


@dataclass(frozen=True)
class MeView:
    user: UserView
    grants: list[Grant]


def normalise_email(value: str | None) -> str | None:
    """Lower-cased and trimmed (05 DM-4); empty means absent."""
    if value is None:
        return None
    cleaned = value.strip().lower()
    return cleaned or None


class IdentityService:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    # -- the caller ------------------------------------------------------------------------------

    def resolve(self, sub: uuid.UUID, email_claim: str | None) -> Principal:
        """Find, link or create the ``app_user`` of ``sub`` and load its grants (CR-7 §2.1)."""
        email = normalise_email(email_claim)

        def work(tx: Transaction) -> Principal:
            user = users.by_sub(tx.session, sub) or self._first_call(tx, sub, email)
            if (
                email is not None
                and user.email != email
                and not users.email_taken(tx.session, email, other_than=user.id)
            ):
                user.email = email
                tx.session.flush()
            if user.status is not AppUserStatus.ACTIVE:
                raise AccountDisabled
            return Principal(user.id, union(rbac.role_grants(tx.session, user.id)))

        return self._uow.run(work)

    @staticmethod
    def _first_call(tx: Transaction, sub: uuid.UUID, email: str | None) -> AppUser:
        if email is None:
            raise EmailUnverified
        migrated = users.by_email(tx.session, email)
        if migrated is not None:
            if migrated.cognito_sub is not None:
                raise IdentityConflict
            migrated.cognito_sub = sub  # a migrated user's first sign-in (05 §9)
            tx.session.flush()
            return migrated
        created = users.insert_jit(tx.session, sub, email)
        if created is not None:
            return created
        # Another request of the same user inserted first; otherwise the email is someone else's.
        winner = users.by_sub(tx.session, sub)
        if winner is None:
            raise IdentityConflict
        return winner

    # -- /me -----------------------------------------------------------------------------------

    def me(self, principal: Principal) -> MeView:
        with self._uow.read() as tx:
            user = users.by_id(tx.session, principal.user_id)
            if user is None:
                raise NotFound
            return MeView(UserView.of(user), sorted(principal.grants.values(), key=_grant_key))

    def update_me(
        self, principal: Principal, expected_version: int | None, changes: Mapping[str, Any]
    ) -> MeView:
        """JSON merge patch of the profile (02 C-5); roles are never written here (API-2)."""
        unknown = set(changes) - PROFILE_FIELDS
        if unknown:
            raise ValueError(f"not profile fields: {sorted(unknown)}")
        with self._uow.transaction() as tx:
            user = users.by_id(tx.session, principal.user_id, for_update=True)
            if user is None:
                raise NotFound
            if expected_version is None or user.version != expected_version:
                raise PreconditionFailed
            for name, value in changes.items():
                setattr(user, name, value)
            tx.session.flush()
            return MeView(UserView.of(user), sorted(principal.grants.values(), key=_grant_key))

    # -- /admin/users ----------------------------------------------------------------------------

    def list_users(
        self, *, q: str | None, role_id: uuid.UUID | None, limit: int, after: PageKeys | None
    ) -> Page[UserView]:
        with self._uow.read() as tx:
            rows, next_after = users.page(
                tx.session, q=q, role_id=role_id, limit=limit, after=after
            )
            return Page([UserView.of(row) for row in rows], next_after)

    def get_user(self, user_id: uuid.UUID) -> UserView:
        with self._uow.read() as tx:
            user = users.by_id(tx.session, user_id)
            if user is None:
                raise NotFound
            return UserView.of(user)


def _grant_key(grant: Grant) -> str:
    return grant.permission.value

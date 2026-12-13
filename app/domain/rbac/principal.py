"""The authenticated caller, resolved once per request (02 C-16, ADR-08)."""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field

from app.domain.errors import PermissionDenied
from app.domain.rbac.permissions import Access, Grant, Permission


@dataclass(frozen=True)
class Principal:
    """``grants`` are read from Postgres on every request, so a revocation applies at once."""

    user_id: uuid.UUID
    grants: Mapping[Permission, Grant] = field(default_factory=dict)

    def holds(self, permission: Permission | Access) -> bool:
        if isinstance(permission, Access):
            return True  # public, any and self: every active signed-in user
        return permission in self.grants

    def grant(self, permission: Permission) -> Grant:
        """The grant with its program types; :class:`PermissionDenied` when not held."""
        held = self.grants.get(permission)
        if held is None:
            raise PermissionDenied
        return held

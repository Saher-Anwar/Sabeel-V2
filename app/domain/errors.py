"""Domain errors: each has a stable snake_case ``code`` (02 C-7). The HTTP status lives in
``app.api.errors`` and the queue behaviour in the workers (06 §2.6), never here.

Messages carry ids and enum values only, never input or PII (04 §2.2).
"""

from typing import ClassVar


class DomainError(Exception):
    """Base of every expected failure a use case can report."""

    code: ClassVar[str] = "domain_error"

    def __init__(self, detail: str | None = None) -> None:
        self.detail = detail
        super().__init__(detail or self.code)


class NotFound(DomainError):
    """Missing, or not visible to the caller: both answer 404 (02 C-4)."""

    code = "not_found"


class OutOfScope(NotFound):
    """The row exists but is outside the caller's grants (program types, ownership)."""


class PermissionDenied(DomainError):
    """The caller holds the permission nowhere (02 C-7a)."""

    code = "forbidden"


class InvalidState(DomainError):
    code = "invalid_state"


class CapacityFull(DomainError):
    code = "capacity_full"


class Duplicate(DomainError):
    code = "duplicate"


class IdempotencyInFlight(DomainError):
    """The same key is still being processed; retry after ``retry_after`` seconds."""

    code = "idempotency_in_flight"

    def __init__(self, retry_after: int = 2) -> None:
        self.retry_after = retry_after
        super().__init__("A request with this Idempotency-Key is still in progress.")


class IdempotencyKeyReused(DomainError):
    code = "idempotency_key_reused"


class PreconditionFailed(DomainError):
    """``If-Match`` does not name the current version."""

    code = "precondition_failed"


class PreconditionRequired(DomainError):
    """``If-Match`` is missing on a PATCH or PUT (02 C-9a)."""

    code = "precondition_required"


class ValidationFailed(DomainError):
    """A rule the request schema cannot express; ``pointer`` names the field (RFC 6901)."""

    code = "validation_failed"

    def __init__(self, pointer: str, code: str, detail: str) -> None:
        self.pointer = pointer
        self.field_code = code
        super().__init__(detail)


class DatabaseUnavailable(DomainError):
    """No database connection could be opened (06 §2.6: 503)."""

    code = "service_unavailable"


# --- identity and RBAC (CR-7) ---------------------------------------------------------------


class EmailUnverified(DomainError):
    """First call of a ``sub`` without a verified ``email`` claim (CR-7 §2.1)."""

    code = "email_unverified"


class IdentityConflict(DomainError):
    """The email belongs to a row of another Cognito user (CR-7 §2.1)."""

    code = "identity_conflict"


class AccountDisabled(DomainError):
    code = "account_disabled"


class SystemRole(DomainError):
    """A default role is editable, not deletable (05 ``role.is_system``)."""

    code = "system_role"


class RoleAssigned(DomainError):
    """A role still assigned to someone cannot be deleted (02 §3.2)."""

    code = "role_assigned"

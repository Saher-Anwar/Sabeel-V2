"""The Container the composition root builds (06 B-9): one per process, shared by every request."""

from dataclasses import dataclass

from app.domain.ports import Clock
from app.services.health import HealthService
from app.services.identity import IdentityService
from app.services.rbac import RbacService


@dataclass(frozen=True)
class Services:
    clock: Clock
    health: HealthService
    identity: IdentityService
    rbac: RbacService

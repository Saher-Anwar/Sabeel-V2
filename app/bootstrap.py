"""Composition root: settings -> adapters -> repositories -> services -> Container (06 §1, B-9).

The engine of the entrypoint's role uses IAM tokens in deployed environments and a password only
in ``local`` and ``ci`` (06 §2.5). ``build_services`` builds the Container the API shares.
"""

from sqlalchemy import Engine

from app.adapters.aws.rds_auth import RdsIamToken
from app.adapters.clock import SystemClock
from app.db.engine import RDS_CA_BUNDLE, DbTarget, PasswordProvider, build_engine
from app.db.session import session_factory
from app.db.uow import UnitOfWork
from app.domain.ports import Clock
from app.services.container import Services
from app.services.health import HealthService
from app.services.identity import IdentityService
from app.services.rbac import RbacService
from app.settings import DbAuth, Settings


class DatabaseNotConfiguredError(RuntimeError):
    """A setting the engine needs is missing (names only, never values)."""

    def __init__(self, setting: str) -> None:
        super().__init__(f"database not configured: set SABEEL_{setting.upper()}")


def database_target(settings: Settings) -> DbTarget:
    if not settings.db_host:
        raise DatabaseNotConfiguredError("db_host")
    if not settings.db_user:
        raise DatabaseNotConfiguredError("db_user")
    iam = settings.db_auth is DbAuth.IAM
    return DbTarget(
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
        user=settings.db_user,
        sslmode="verify-full" if iam else "prefer",
        sslrootcert=RDS_CA_BUNDLE if iam else None,
        application_name=f"sabeel-{settings.environment.value}",
    )


def database_engine(settings: Settings) -> Engine:
    """The engine of this entrypoint. No connection is opened until the first transaction."""
    target = database_target(settings)
    password: PasswordProvider
    if settings.db_auth is DbAuth.IAM:
        password = RdsIamToken(
            host=target.host, port=target.port, user=target.user, region=settings.region
        )
    else:
        if settings.db_password is None:
            raise DatabaseNotConfiguredError("db_password")
        secret = settings.db_password
        password = secret.get_secret_value
    return build_engine(target, password)


def services_for(engine: Engine, clock: Clock | None = None) -> Services:
    """The Container over one engine (tests pass a Testcontainers engine and a frozen clock)."""
    uow = UnitOfWork(session_factory(engine))
    clock = clock or SystemClock()
    return Services(
        clock=clock,
        health=HealthService(uow),
        identity=IdentityService(uow),
        rbac=RbacService(uow, clock),
    )


def build_services(settings: Settings) -> Services:
    """No connection is opened here: the pool connects on the first transaction."""
    return services_for(database_engine(settings))


def after_restore(engine: Engine) -> None:
    """SnapStart after-restore hook (06 B-R2): close the connections the snapshot may still hold.

    The next checkout opens a new connection with a new IAM token.
    """
    engine.dispose()

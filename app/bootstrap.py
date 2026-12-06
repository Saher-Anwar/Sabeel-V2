"""Composition root: settings -> adapters -> repositories -> services -> Container (06 §1, B-9).

M2 wires the database: the engine for the entrypoint's role, with IAM tokens in deployed
environments and a password only in ``local`` and ``ci`` (06 §2.5). The Container arrives with the
services (M3).
"""

from sqlalchemy import Engine

from app.adapters.aws.rds_auth import RdsIamToken
from app.db.engine import RDS_CA_BUNDLE, DbTarget, PasswordProvider, build_engine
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


def after_restore(engine: Engine) -> None:
    """SnapStart after-restore hook (06 B-R2): close the connections the snapshot may still hold.

    The next checkout opens a new connection with a new IAM token. M3 registers the hook with
    ``snapshot_restore_py`` and clears the Container's caches there too.
    """
    engine.dispose()

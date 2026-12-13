"""Role setup, ``alembic upgrade head`` and the first Admin (Lambda ``migrate``; 06 §3, 01 A-7).

1. With ``SABEEL_DB_MASTER_SECRET_ARN`` (RDS): read the master secret and, as the master user,
   create or update the roles and the schema (CR-6 §2.1). Idempotent, so it runs every time.
2. As ``app_migrator`` (``SABEEL_DB_USER``): upgrade in one transaction and return the revision,
   which CI compares with the head of the release it deployed.
3. With the event field ``bootstrap_admin_email``: assign Admin to that user while nobody holds
   ``rbac.manage`` (CR-7 §2.2); the result field ``bootstrap_admin`` says what happened.

Imports are lazy so the cold start stays small (06 B-R1). Nothing here logs the email.
"""

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.settings import Settings


class WrongMigrationRoleError(RuntimeError):
    def __init__(self, user: str | None) -> None:
        super().__init__(f"migrate runs only as app_migrator, not {user!r}")


def _set_up_roles(settings: Settings, secret_arn: str) -> None:
    import psycopg

    from app.adapters.aws.rds_master import read_master_credentials
    from app.bootstrap import database_target
    from app.db.roles import run_role_setup
    from app.settings import DbAuth

    master = read_master_credentials(secret_arn, settings.region)
    target = database_target(settings)

    def connect() -> psycopg.Connection[tuple[Any, ...]]:
        return psycopg.connect(
            host=target.host,
            port=target.port,
            dbname=target.database,
            user=master.username,
            password=master.password,
            sslmode=target.sslmode,
            sslrootcert=str(target.sslrootcert) if target.sslrootcert else None,
            connect_timeout=5,
            application_name="sabeel-migrate-roles",
        )

    # Local and CI log in with a password; on RDS the login roles have none (IAM only).
    password = None
    if settings.db_auth is DbAuth.PASSWORD and settings.db_password is not None:
        password = settings.db_password.get_secret_value()
    run_role_setup(connect, target.database, master.username, password)


def handler(event: dict[str, Any], context: object) -> dict[str, str | None]:
    from app.bootstrap import database_engine
    from app.db.migrate import upgrade_to_head
    from app.db.roles import MIGRATOR
    from app.db.session import session_factory
    from app.db.uow import UnitOfWork
    from app.services.rbac.first_admin import assign_first_admin
    from app.settings import get_settings

    settings = get_settings()
    if settings.db_user != MIGRATOR:
        raise WrongMigrationRoleError(settings.db_user)
    if settings.db_master_secret_arn:
        _set_up_roles(settings, settings.db_master_secret_arn)
    engine = database_engine(settings)
    try:
        with engine.begin() as connection:
            revision = upgrade_to_head(connection)
        result: dict[str, str | None] = {"revision": revision}
        email = event.get("bootstrap_admin_email")
        if isinstance(email, str) and email.strip():
            outcome = assign_first_admin(UnitOfWork(session_factory(engine)), email)
            result["bootstrap_admin"] = outcome.value
        return result
    finally:
        engine.dispose()

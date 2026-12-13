"""Alembic upgrade, invoked by CI after each apply (Lambda ``migrate``; 06 §3, 01 A-7).

Connects as ``app_migrator`` (``SABEEL_DB_USER``), runs ``alembic upgrade head`` in one transaction
and returns the revision, which CI compares with the head of the release it deployed. Imports are
lazy so the cold start stays small (06 B-R1).
"""

from typing import Any


class WrongMigrationRoleError(RuntimeError):
    def __init__(self, user: str | None) -> None:
        super().__init__(f"migrate runs only as app_migrator, not {user!r}")


def handler(event: dict[str, Any], context: object) -> dict[str, str | None]:
    from app.bootstrap import database_engine
    from app.db.migrate import upgrade_to_head
    from app.db.roles import MIGRATOR
    from app.settings import get_settings

    settings = get_settings()
    if settings.db_user != MIGRATOR:
        raise WrongMigrationRoleError(settings.db_user)
    engine = database_engine(settings)
    try:
        with engine.begin() as connection:
            revision = upgrade_to_head(connection)
    finally:
        engine.dispose()
    return {"revision": revision}

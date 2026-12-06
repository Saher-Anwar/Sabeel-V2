"""Alembic environment (05 §7): connect as ``app_migrator``, create every object as ``app_owner``.

The migrate entrypoint and the tests pass an open connection in ``config.attributes``; the CLI
builds one from the app settings (``SABEEL_DB_USER=app_migrator``).
"""

from alembic import context
from app.db.models import Base
from app.db.roles import OWNER, SCHEMA
from sqlalchemy import Connection, text

config = context.config


def include_name(name: str | None, type_: str, parent_names: object) -> bool:
    """Only schema ``app`` (Alembic reports the connection's default schema as ``None``)."""
    return name == SCHEMA if type_ == "schema" else True


def run(connection: Connection) -> None:
    if connection.dialect.default_schema_name == SCHEMA:
        # Reflection would then drop the ``app.`` prefix and every comparison would differ.
        raise SystemExit(f"migrate with a role whose search_path does not start with {SCHEMA}")
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        include_schemas=True,
        include_name=include_name,
        version_table_schema=SCHEMA,
    )
    with context.begin_transaction():
        connection.execute(text(f"SET LOCAL ROLE {OWNER}"))
        context.run_migrations()


if context.is_offline_mode():
    raise SystemExit("offline (--sql) migrations are not supported")

given: Connection | None = config.attributes.get("connection")
if given is not None:
    run(given)
else:
    from app.bootstrap import database_engine
    from app.settings import get_settings

    engine = database_engine(get_settings())  # the ADR-14 and unknown-setting checks too
    try:
        with engine.connect() as connection:
            run(connection)
            connection.commit()
    finally:
        engine.dispose()

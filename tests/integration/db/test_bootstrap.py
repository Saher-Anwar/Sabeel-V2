"""Database wiring at the edges: the SnapStart restore hook (T-ARC-05), the ``migrate`` Lambda
and the local setup script (05 §7, 06 §3)."""

import uuid
from collections.abc import Callable, Iterator

import psycopg
import pytest
from app.bootstrap import after_restore
from app.db.engine import DbTarget, build_engine
from app.db.migrate import current_revision
from app.db.roles import MIGRATOR
from app.entrypoints.migrate import WrongMigrationRoleError, handler
from app.settings import get_settings
from scripts import db_setup
from sqlalchemy import Connection, text

from tests.conftest import ROLE_PASSWORD, PostgresServer
from tests.integration.db.conftest import EngineAs

SetEnv = Callable[..., None]


def _pid(connection: Connection) -> int:
    return int(connection.execute(text("SELECT pg_backend_pid()")).scalar_one())


@pytest.mark.tid("T-ARC-05")
def test_t_arc_05_the_after_restore_hook_drops_pooled_connections(engine_as: EngineAs) -> None:
    engine = engine_as("app_api")
    with engine.connect() as connection:
        before = _pid(connection)
    after_restore(engine)
    with engine.connect() as connection:
        assert _pid(connection) != before  # a new connection, not the snapshot's


@pytest.fixture
def empty_database(postgres_server: PostgresServer) -> Iterator[str]:
    """A database with roles and schema but no migration, as CI finds it before the first run."""
    name = f"e_{uuid.uuid4().hex}"
    admin = postgres_server.dsn("postgres")
    try:
        db_setup.prepare(admin, name, ROLE_PASSWORD)
        yield name
    finally:
        with psycopg.connect(admin, autocommit=True) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def _settings(environ: SetEnv, server: PostgresServer, database: str, user: str) -> None:
    environ(
        SABEEL_ENVIRONMENT="ci",
        SABEEL_NOTIFICATIONS_MODE="off",
        SABEEL_DB_AUTH="password",
        SABEEL_DB_HOST=server.host,
        SABEEL_DB_PORT=str(server.port),
        SABEEL_DB_NAME=database,
        SABEEL_DB_USER=user,
        SABEEL_DB_PASSWORD=ROLE_PASSWORD,
    )
    get_settings.cache_clear()


@pytest.fixture
def clear_settings() -> Iterator[None]:
    yield
    get_settings.cache_clear()


@pytest.mark.usefixtures("clear_settings")
def test_the_migrate_lambda_upgrades_to_head_and_returns_the_revision(
    environ: SetEnv, postgres_server: PostgresServer, empty_database: str
) -> None:
    _settings(environ, postgres_server, empty_database, "app_migrator")
    assert handler({}, None) == {"revision": "0001"}
    assert handler({}, None) == {"revision": "0001"}  # a second run changes nothing


@pytest.mark.usefixtures("clear_settings")
def test_the_migrate_lambda_refuses_any_other_role(
    environ: SetEnv, postgres_server: PostgresServer, empty_database: str
) -> None:
    _settings(environ, postgres_server, empty_database, "app_api")
    with pytest.raises(WrongMigrationRoleError, match="app_api"):
        handler({}, None)


def test_db_setup_prepares_and_migrates_a_new_database(
    postgres_server: PostgresServer, environ: SetEnv
) -> None:
    environ(SABEEL_ENVIRONMENT="ci")
    name = f"d_{uuid.uuid4().hex}"
    admin = postgres_server.dsn("postgres")
    args = ["--admin-dsn", admin, "--database", name, "--password", ROLE_PASSWORD]
    try:
        assert db_setup.main(args) == 0
        assert db_setup.main(args) == 0  # idempotent
        with psycopg.connect(postgres_server.dsn(name)) as conn:
            version = conn.execute("SELECT version_num FROM app.alembic_version").fetchone()
        assert version == ("0001",)
    finally:
        with psycopg.connect(admin, autocommit=True) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.mark.parametrize(
    ("environment", "args"),
    [
        ("prod", ["--admin-dsn", "x", "--password", "y"]),
        (None, ["--admin-dsn", "x", "--password", "y"]),  # unset is not "local"
        ("local", ["--admin-dsn", "x"]),
    ],
)
def test_db_setup_refuses_deployed_or_unset_environments_and_missing_inputs(
    environ: SetEnv, environment: str | None, args: list[str]
) -> None:
    if environment is not None:
        environ(SABEEL_ENVIRONMENT=environment)
    assert db_setup.main(args) == 2


def test_current_revision_of_an_unmigrated_database_is_none(
    postgres_server: PostgresServer, empty_database: str
) -> None:
    server = postgres_server
    target = DbTarget(server.host, server.port, empty_database, MIGRATOR, sslmode="disable")
    engine = build_engine(target, lambda: ROLE_PASSWORD)
    try:
        with engine.begin() as connection:
            assert current_revision(connection) is None
            assert connection.execute(text("SELECT current_user")).scalar_one() == MIGRATOR
    finally:
        engine.dispose()

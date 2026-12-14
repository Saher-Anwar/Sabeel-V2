"""The ``migrate`` function on RDS terms (CR-6 §2.1) and the first Admin (CR-7 §2.2).

``rds_like_server`` is a fresh PostgreSQL 18 where, as on RDS, a non-superuser CREATEROLE master
owns the database and nothing else exists: ``migrate`` must create the roles and the schema
itself from the master secret (in moto), then upgrade as ``app_migrator``.
"""

import json
import uuid
from collections.abc import Callable, Iterator

import boto3
import psycopg
import pytest
from app.entrypoints.migrate import handler
from app.settings import get_settings
from moto import mock_aws

from tests.conftest import POSTGRES_IMAGE, ROLE_PASSWORD, Database

SetEnv = Callable[..., None]
MASTER = "sabeel_admin"
MASTER_PASSWORD = "master-test-only"
REGION = "us-east-1"


@pytest.fixture(scope="module")
def rds_like_server() -> Iterator[tuple[str, int]]:
    from testcontainers.community.postgres import PostgresContainer

    with PostgresContainer(POSTGRES_IMAGE, driver=None) as container:
        host = container.get_container_host_ip()
        port = int(container.get_exposed_port(container.port))
        dsn = (
            f"host={host} port={port} user={container.username} "
            f"password={container.password} dbname=postgres"
        )
        with psycopg.connect(dsn, autocommit=True) as root:
            root.execute(
                f"CREATE ROLE {MASTER} LOGIN CREATEROLE CREATEDB PASSWORD '{MASTER_PASSWORD}'"
            )
            root.execute(f"CREATE DATABASE sabeel OWNER {MASTER}")
        yield host, port


@pytest.fixture
def master_secret(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    with mock_aws():
        client = boto3.client(
            "secretsmanager",
            region_name=REGION,
            aws_access_key_id="testing",
            aws_secret_access_key="testing",
        )
        arn = client.create_secret(
            Name="rds!db-test",
            SecretString=json.dumps({"username": MASTER, "password": MASTER_PASSWORD}),
        )["ARN"]
        monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
        monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
        yield arn


def configure(environ: SetEnv, host: str, port: int, database: str, **extra: str) -> None:
    environ(
        SABEEL_ENVIRONMENT="ci",
        SABEEL_NOTIFICATIONS_MODE="off",
        SABEEL_DB_AUTH="password",
        SABEEL_DB_HOST=host,
        SABEEL_DB_PORT=str(port),
        SABEEL_DB_NAME=database,
        SABEEL_DB_USER="app_migrator",
        SABEEL_DB_PASSWORD=ROLE_PASSWORD,
        **extra,
    )
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def clear_settings() -> Iterator[None]:
    yield
    get_settings.cache_clear()


@pytest.mark.tid("T-MIG-01")
def test_migrate_creates_roles_and_schema_as_the_master_then_upgrades(
    rds_like_server: tuple[str, int], master_secret: str, environ: SetEnv
) -> None:
    host, port = rds_like_server
    configure(environ, host, port, "sabeel", SABEEL_DB_MASTER_SECRET_ARN=master_secret)

    assert handler({}, None) == {"revision": "0002"}
    assert handler({}, None) == {"revision": "0002"}  # every run repeats the idempotent setup

    master_dsn = f"host={host} port={port} user={MASTER} password={MASTER_PASSWORD} dbname=sabeel"
    with psycopg.connect(master_dsn) as conn:
        owner = conn.execute(
            "SELECT nspowner::regrole::text FROM pg_namespace WHERE nspname = 'app'"
        ).fetchone()
        roles = {r[0] for r in conn.execute("SELECT rolname FROM pg_roles WHERE rolname ~ '^app_'")}
        super_ = conn.execute("SELECT rolsuper FROM pg_roles WHERE rolname = %s", (MASTER,))
        assert super_.fetchone() == (False,)
    assert owner == ("app_owner",)
    assert roles == {"app_owner", "app_migrator", "app_api", "app_worker", "app_jobs"}
    api_dsn = f"host={host} port={port} user=app_api password={ROLE_PASSWORD} dbname=sabeel"
    with psycopg.connect(api_dsn) as conn:
        assert conn.execute("SELECT count(*) FROM role WHERE is_system").fetchone() == (5,)


def _add_user(database: Database, email: str) -> uuid.UUID:
    user_id = uuid.uuid4()
    with psycopg.connect(database.dsn) as conn:
        conn.execute(
            "INSERT INTO app.app_user (id, email, cognito_sub) VALUES (%s, %s, %s)",
            (user_id, email, uuid.uuid4()),
        )
    return user_id


def _admins(database: Database) -> list[uuid.UUID]:
    with psycopg.connect(database.dsn) as conn:
        rows = conn.execute(
            "SELECT a.app_user_id FROM app.role_assignment a JOIN app.role r ON r.id = a.role_id"
            " WHERE r.name = 'Admin'"
        )
        return [row[0] for row in rows]


def test_the_first_admin_is_assigned_once(database: Database, environ: SetEnv) -> None:
    """CR-7 §2.2 (07 has no ID for it): only while nobody holds rbac.manage."""
    first = _add_user(database, "founder@example.test")
    second = _add_user(database, "later@example.test")
    configure(environ, database.server.host, database.server.port, database.name)

    missing = handler({"bootstrap_admin_email": "nobody@example.test"}, None)
    assigned = handler({"bootstrap_admin_email": " Founder@Example.TEST "}, None)
    again = handler({"bootstrap_admin_email": "later@example.test"}, None)

    assert missing == {"revision": "0002", "bootstrap_admin": "user_not_found"}
    assert assigned == {"revision": "0002", "bootstrap_admin": "assigned"}
    assert again == {"revision": "0002", "bootstrap_admin": "admin_exists"}
    assert _admins(database) == [first]
    assert second not in _admins(database)
    assert handler({"bootstrap_admin_email": "  "}, None) == {"revision": "0002"}

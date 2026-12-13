"""Shared pytest wiring (07 §2).

* Level markers (unit, property, integration, contract, system, load) are applied from the
  directory a test lives in, so a test cannot lack one.
* ``@pytest.mark.tid("T-ARC-01")`` names the Test ID of 07 §4 a test implements.
* Hypothesis profiles: ``pr`` (100 examples, fixed seed) and ``nightly`` (1,000, seed printed).
* Fixtures: ``clock``; ``environ`` (an empty process environment for settings tests); and the
  real PostgreSQL 18 of 07 T-2: one container per session, one database per test cloned from a
  template, so a test can commit for real and tests never share rows. The template is migrated
  once per session, as production is (``create_migrated_database``, T-MIG-01).
* T-MIG-05 mode: with ``TEST_POSTGRES_DSN`` and ``TEST_TEMPLATE_DATABASE`` set, the tests clone a
  template someone else prepared (a newer release's schema) and skip ``release_schema`` tests.

Autouse fixtures that belong to later milestones (07 §2): the Stripe invariant checker and the
``other-accounts-untouched`` check (M7), the log canary capture (M14).
"""

import os
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING
from unittest import mock

import pytest
from hypothesis import settings as hypothesis_settings

from tests.fakes import FrozenClock
from tests.oracles.catalogue import TEST_ID

if TYPE_CHECKING:
    from app.db.engine import DbTarget
    from testcontainers.community.postgres import PostgresContainer

TESTS_DIR = Path(__file__).resolve().parent
LEVELS = ("unit", "property", "integration", "contract", "system", "load")

POSTGRES_IMAGE = "postgres:18"  # same major version as RDS (ADR-05, 07 §1)
TEMPLATE_DATABASE = "sabeel_template"
ROLE_PASSWORD = "sabeel-test"  # the login roles of 05 §7 use password auth only in tests and local

hypothesis_settings.register_profile("pr", max_examples=100, derandomize=True, deadline=None)
hypothesis_settings.register_profile("nightly", max_examples=1000, deadline=None, print_blob=True)
hypothesis_settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "pr"))


# T-MIG-05 (scripts/expand_contract.py): run against a template migrated by another release.
EXTERNAL_DSN = os.environ.get("TEST_POSTGRES_DSN")
EXTERNAL_TEMPLATE = os.environ.get("TEST_TEMPLATE_DATABASE")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    skip_release_schema = pytest.mark.skip(reason="asserts this release's exact schema (T-MIG-05)")
    for item in items:
        if EXTERNAL_TEMPLATE and item.get_closest_marker("release_schema"):
            item.add_marker(skip_release_schema)
        relative = Path(item.path).resolve().relative_to(TESTS_DIR)
        level = relative.parts[0]
        if level not in LEVELS:
            raise pytest.UsageError(
                f"{relative}: tests live in one of tests/{{{','.join(LEVELS)}}} (07 §2)"
            )
        item.add_marker(getattr(pytest.mark, level))
        for marker in item.iter_markers("tid"):
            ids = [str(arg) for arg in marker.args]
            if len(ids) != 1 or not TEST_ID.match(ids[0]):
                raise pytest.UsageError(
                    f"{item.nodeid}: tid takes one Test ID such as 'T-ARC-01', got {ids}"
                )


@pytest.fixture(autouse=True)
def clock() -> FrozenClock:
    """A frozen clock; tests that need time request it and call ``advance()``."""
    return FrozenClock(datetime(2026, 1, 15, 12, 0, tzinfo=UTC))


@pytest.fixture
def environ() -> Iterator[Callable[..., None]]:
    """Empty the process environment for the test; the callable adds variables to it."""
    with mock.patch.dict(os.environ, {}, clear=True):

        def set_env(**values: str) -> None:
            os.environ.update(values)

        yield set_env


# --- PostgreSQL 18 (07 T-2, §2 "Database per test") -----------------------------------------


@dataclass(frozen=True)
class PostgresServer:
    host: str
    port: int
    user: str
    password: str

    def dsn(self, database: str) -> str:
        return (
            f"host={self.host} port={self.port} user={self.user} "
            f"password={self.password} dbname={database}"
        )


@dataclass(frozen=True)
class Database:
    """One test's private database, cloned from the template. ``dsn`` connects as the superuser."""

    server: PostgresServer
    name: str
    dsn: str

    def target(self, role: str) -> DbTarget:
        """Where a login role of 05 §7 (``app_api`` …) connects; its password is ROLE_PASSWORD."""
        from app.db.engine import DbTarget

        return DbTarget(self.server.host, self.server.port, self.name, role, sslmode="disable")

    def dsn_as(self, role: str) -> str:
        return (
            f"host={self.server.host} port={self.server.port} user={role} "
            f"password={ROLE_PASSWORD} dbname={self.name}"
        )


@pytest.fixture(scope="session")
def postgres_server() -> Iterator[PostgresServer]:
    if EXTERNAL_DSN:
        from psycopg import conninfo

        params = conninfo.conninfo_to_dict(EXTERNAL_DSN)
        yield PostgresServer(
            host=str(params["host"]),
            port=int(params.get("port") or 5432),
            user=str(params["user"]),
            password=str(params["password"]),
        )
        return
    from testcontainers.community.postgres import PostgresContainer

    container: PostgresContainer
    with PostgresContainer(POSTGRES_IMAGE, driver=None) as container:
        yield PostgresServer(
            host=container.get_container_host_ip(),
            port=int(container.get_exposed_port(container.port)),
            user=container.username,
            password=container.password,
        )


def create_migrated_database(server: PostgresServer, name: str) -> None:
    """An empty database brought to head the way production is: roles and schema set up by an
    administrator, then ``alembic upgrade head`` as ``app_migrator`` (T-MIG-01, 05 §7)."""
    from scripts import db_setup

    db_setup.prepare(server.dsn("postgres"), name, ROLE_PASSWORD)
    db_setup.migrate(server.dsn("postgres"), name, ROLE_PASSWORD)


@pytest.fixture(scope="session")
def template_database(postgres_server: PostgresServer) -> str:
    if EXTERNAL_TEMPLATE:
        return EXTERNAL_TEMPLATE
    create_migrated_database(postgres_server, TEMPLATE_DATABASE)
    return TEMPLATE_DATABASE


@pytest.fixture
def database(postgres_server: PostgresServer, template_database: str) -> Iterator[Database]:
    """A fresh database per test: ``CREATE DATABASE ... TEMPLATE``, dropped afterwards."""
    import psycopg
    from app.db.roles import database_sql

    name = f"t_{uuid.uuid4().hex}"
    with psycopg.connect(postgres_server.dsn("postgres"), autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}" TEMPLATE "{template_database}"')
    try:
        with psycopg.connect(postgres_server.dsn(name), autocommit=True) as admin:
            for statement in database_sql(name):  # database ACLs are not copied from a template
                admin.execute(statement)
        yield Database(server=postgres_server, name=name, dsn=postgres_server.dsn(name))
    finally:
        with psycopg.connect(postgres_server.dsn("postgres"), autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')

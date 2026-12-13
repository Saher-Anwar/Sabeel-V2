"""The API over a real database: ``harness.user("Admin").http.get(...)`` (07 §2).

Each test gets the app wired to its own database as ``app_api`` with the frozen clock, and callers
whose claims ``ApiGatewayScope`` injects. Rows are seeded through the same role.
"""

import io
import json
import logging
import uuid
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import Any

import pytest
from app.bootstrap import services_for
from app.db.models import Role, RoleAssignment, RolePermission, RoleProgramScope
from app.db.session import session_factory
from app.db.uow import UnitOfWork
from app.domain.enums import ProgramType
from app.main import create_app
from app.observability.logging import LOGGER
from app.settings import Environment, NotificationsMode, Settings
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select

from tests.factories import make_user
from tests.fakes import ApiGatewayScope, FrozenClock
from tests.integration.conftest import EngineAs

SETTINGS = Settings(environment=Environment.CI, notifications_mode=NotificationsMode.OFF)
BASE_URL = "https://api.test"


def make_app(engine: Engine, clock: FrozenClock) -> FastAPI:
    services = services_for(engine, clock)
    return create_app(SETTINGS, build_services=lambda: services)


def client(app: FastAPI, claims: dict[str, Any] | None) -> TestClient:
    return TestClient(ApiGatewayScope(app, claims), base_url=BASE_URL)


def claims_of(sub: uuid.UUID, email: str | None) -> dict[str, Any]:
    found: dict[str, Any] = {"sub": str(sub), "token_use": "access"}
    if email is not None:
        found["email"] = email
    return found


@dataclass(frozen=True)
class Caller:
    user_id: uuid.UUID | None
    sub: uuid.UUID | None
    email: str | None
    http: TestClient


class Harness:
    def __init__(self, app: FastAPI, uow: UnitOfWork) -> None:
        self.app = app
        self.uow = uow

    def anonymous(self) -> Caller:
        return Caller(None, None, None, client(self.app, None))

    def signed_in(self, sub: uuid.UUID, email: str | None) -> Caller:
        """Claims only: the row is created (or not) by the first call."""
        return Caller(None, sub, email, client(self.app, claims_of(sub, email)))

    def user(self, *roles: str, **columns: Any) -> Caller:
        """An existing user holding the named roles (seeded by 0002 or made with ``role``)."""
        sub = uuid.uuid4()
        with self.uow.transaction() as tx:
            row = make_user(tx.session, cognito_sub=sub, **columns)
            for name in roles:
                role_id = tx.session.scalars(select(Role.id).where(Role.name == name)).one()
                tx.session.add(RoleAssignment(app_user_id=row.id, role_id=role_id))
            user_id, email = row.id, row.email
        return Caller(user_id, sub, email, client(self.app, claims_of(sub, email)))

    def role(
        self, name: str, permissions: Iterable[str], program_types: Iterable[ProgramType] = ()
    ) -> uuid.UUID:
        with self.uow.transaction() as tx:
            role = Role(id=uuid.uuid7(), name=name)
            tx.session.add(role)
            tx.session.flush()
            tx.session.add_all(RolePermission(role_id=role.id, permission=p) for p in permissions)
            tx.session.add_all(
                RoleProgramScope(role_id=role.id, program_type=t) for t in program_types
            )
            return role.id

    def role_id(self, name: str) -> uuid.UUID:
        with self.uow.read() as tx:
            return tx.session.scalars(select(Role.id).where(Role.name == name)).one()


@pytest.fixture
def make_harness(engine_as: EngineAs, clock: FrozenClock) -> Callable[[], Harness]:
    """A new app with its own pool of one: N of them run N requests in parallel."""

    def make() -> Harness:
        engine = engine_as("app_api")
        return Harness(make_app(engine, clock), UnitOfWork(session_factory(engine)))

    return make


@pytest.fixture
def harness(make_harness: Callable[[], Harness]) -> Harness:
    return make_harness()


def idem() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid.uuid4())}


class Logs:
    """What ``LOGGER`` wrote, through its own (redacting) formatter."""

    def __init__(self, stream: io.StringIO) -> None:
        self._stream = stream

    @property
    def text(self) -> str:
        return self._stream.getvalue()

    def records(self) -> list[dict[str, Any]]:
        return [json.loads(line) for line in self.text.splitlines() if line.strip()]

    def named(self, message: str) -> list[dict[str, Any]]:
        return [r for r in self.records() if r.get("message") == message]


@pytest.fixture
def logs() -> Iterator[Logs]:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(LOGGER.registered_formatter)
    target = logging.getLogger(LOGGER.service)
    target.addHandler(handler)
    try:
        yield Logs(stream)
    finally:
        target.removeHandler(handler)

"""Engines and Units of Work that connect as the login roles of 05 §7, on the test's database."""

from collections.abc import Callable, Iterator

import pytest
from app.db.engine import build_engine
from app.db.session import session_factory
from app.db.uow import UnitOfWork
from sqlalchemy import Engine

from tests.conftest import ROLE_PASSWORD, Database

EngineAs = Callable[[str], Engine]


@pytest.fixture
def engine_as(database: Database) -> Iterator[EngineAs]:
    """``engine_as("app_worker")``: a pool-of-one engine for that role; disposed after the test."""
    engines: list[Engine] = []

    def make(role: str) -> Engine:
        engine = build_engine(database.target(role), lambda: ROLE_PASSWORD)
        engines.append(engine)
        return engine

    yield make
    for engine in engines:
        engine.dispose()


@pytest.fixture
def api(engine_as: EngineAs) -> UnitOfWork:
    """The Unit of Work the ``api`` Lambda uses: role ``app_api``."""
    return UnitOfWork(session_factory(engine_as("app_api")))

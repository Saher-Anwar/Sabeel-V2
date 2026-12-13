"""Unit of Work and the one-connection pool against real PostgreSQL 18 (06 §2.2, 01 A-9).

T-ARC-05 (UoW part): the open-transaction flag is set exactly while a transaction is open.
T-ARC-06 (pool part): a second checkout while one connection is held fails within ``pool_timeout``.
"""

import threading
import time
from collections.abc import Iterator

import psycopg
import pytest
from app.db.engine import POOL_TIMEOUT_SECONDS, DbTarget, build_engine
from app.db.session import session_factory
from app.db.uow import CommitInReadError, NestedTransactionError, Transaction, UnitOfWork
from app.domain.transaction import WriteInTransaction, ensure_no_open_transaction, transaction_open
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError, InternalError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from sqlalchemy.orm import Session

from tests.conftest import Database


@pytest.fixture
def scratch(database: Database) -> Database:
    with psycopg.connect(database.dsn, autocommit=True) as conn:
        conn.execute("CREATE TABLE public.scratch (id int PRIMARY KEY, note text)")
        # nextval() is not rolled back, so it counts attempts across retries.
        conn.execute("CREATE SEQUENCE public.attempts")
    return database


class PasswordCounter:
    def __init__(self, password: str) -> None:
        self.password = password
        self.calls = 0

    def __call__(self) -> str:
        self.calls += 1
        return self.password


@pytest.fixture
def password(database: Database) -> PasswordCounter:
    return PasswordCounter(database.server.password)


@pytest.fixture
def engine(scratch: Database, password: PasswordCounter) -> Iterator[Engine]:
    target = DbTarget(
        host=scratch.server.host,
        port=scratch.server.port,
        database=scratch.name,
        user=scratch.server.user,
        sslmode="disable",
    )
    engine = build_engine(target, password)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def uow(engine: Engine) -> UnitOfWork:
    return UnitOfWork(session_factory(engine))


def count(uow: UnitOfWork) -> int:
    with uow.read() as tx:
        return int(tx.session.execute(text("SELECT count(*) FROM public.scratch")).scalar_one())


def raise_sqlstate(session: Session, code: str) -> None:
    """Raise a real PostgreSQL error with the given SQLSTATE."""
    statement = f"DO $$ BEGIN RAISE EXCEPTION 'injected' USING ERRCODE = '{code}'; END $$"
    session.execute(text(statement))


# --- T-ARC-05: the flag follows the transaction ----------------------------------------------


@pytest.mark.tid("T-ARC-05")
def test_t_arc_05_flag_is_set_inside_a_uow_transaction_and_cleared_after(uow: UnitOfWork) -> None:
    assert transaction_open() is False
    with uow.transaction():
        assert transaction_open() is True
        with pytest.raises(WriteInTransaction):
            ensure_no_open_transaction("sub_create")
    assert transaction_open() is False
    ensure_no_open_transaction("sub_create")


@pytest.mark.tid("T-ARC-05")
def test_t_arc_05_flag_is_set_in_a_read_transaction_too(uow: UnitOfWork) -> None:
    with uow.read():
        assert transaction_open() is True
    assert transaction_open() is False


# --- commit, rollback, read-only ---------------------------------------------------------------


def test_transaction_commits_when_the_block_exits_normally(uow: UnitOfWork) -> None:
    with uow.transaction() as tx:
        tx.session.execute(text("INSERT INTO public.scratch VALUES (1, 'a')"))
    assert count(uow) == 1


def test_transaction_rolls_back_on_any_exception(uow: UnitOfWork) -> None:
    def insert_then_fail() -> None:
        with uow.transaction() as tx:
            tx.session.execute(text("INSERT INTO public.scratch VALUES (1, 'a')"))
            raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        insert_then_fail()
    assert count(uow) == 0
    assert transaction_open() is False


def test_read_transaction_refuses_writes(uow: UnitOfWork) -> None:
    with pytest.raises(InternalError, match="read-only"), uow.read() as tx:
        tx.session.execute(text("INSERT INTO public.scratch VALUES (1, 'a')"))
    assert count(uow) == 0


def test_a_commit_inside_a_read_transaction_is_refused(uow: UnitOfWork) -> None:
    """After a commit the session would autobegin a writable transaction."""
    with pytest.raises(CommitInReadError), uow.read() as tx:
        tx.session.commit()
    assert transaction_open() is False


def test_read_transaction_never_commits(uow: UnitOfWork) -> None:
    with uow.read() as tx:
        tx.session.execute(text("SELECT 1"))
    with uow.transaction() as tx:
        tx.session.execute(text("INSERT INTO public.scratch VALUES (2, 'b')"))
    assert count(uow) == 1


def test_a_nested_transaction_fails_at_once_instead_of_waiting_for_the_pool(
    uow: UnitOfWork,
) -> None:
    started = time.monotonic()
    with uow.transaction(), pytest.raises(NestedTransactionError), uow.transaction():
        pass  # pragma: no cover - never entered
    assert time.monotonic() - started < POOL_TIMEOUT_SECONDS


# --- retry: one retry on 40001 / 40P01, none on 55P03 (05 §6, 06 §2.2) ------------------------


@pytest.mark.parametrize("sqlstate", ["40001", "40P01"])
def test_run_retries_a_serialization_failure_or_deadlock_once(
    uow: UnitOfWork, sqlstate: str
) -> None:
    def work(tx: Transaction) -> str:
        attempt = tx.session.execute(text("SELECT nextval('public.attempts')")).scalar_one()
        tx.session.execute(text("INSERT INTO public.scratch VALUES (:n, 'x')"), {"n": attempt})
        if attempt == 1:
            raise_sqlstate(tx.session, sqlstate)
        return "done"

    assert uow.run(work) == "done"
    with uow.read() as tx:
        rows = tx.session.execute(text("SELECT id FROM public.scratch")).scalars().all()
    assert rows == [2]  # the first attempt rolled back


def test_run_gives_up_after_the_second_serialization_failure(uow: UnitOfWork) -> None:
    calls: list[int] = []

    def work(tx: Transaction) -> None:
        calls.append(1)
        raise_sqlstate(tx.session, "40001")

    with pytest.raises(DBAPIError) as caught:
        uow.run(work)
    assert getattr(caught.value.orig, "sqlstate", None) == "40001"
    assert len(calls) == 2


def test_run_does_not_retry_a_lock_timeout(uow: UnitOfWork) -> None:
    calls: list[int] = []

    def work(tx: Transaction) -> None:
        calls.append(1)
        raise_sqlstate(tx.session, "55P03")

    with pytest.raises(OperationalError):
        uow.run(work)
    assert len(calls) == 1


def test_run_does_not_retry_other_errors(uow: UnitOfWork) -> None:
    calls: list[int] = []

    def work(_: Transaction) -> None:
        calls.append(1)
        raise ValueError("not a database error")

    with pytest.raises(ValueError, match="not a database error"):
        uow.run(work)
    assert len(calls) == 1


# --- T-ARC-06: one connection per request (pool size 1, 06 §2.2, B-R3) -------------------------


@pytest.mark.tid("T-ARC-06")
def test_t_arc_06_second_checkout_fails_within_pool_timeout(
    engine: Engine, uow: UnitOfWork
) -> None:
    with engine.connect():  # a dependency that holds the one connection
        started = time.monotonic()
        with pytest.raises(PoolTimeoutError), uow.transaction():
            pass  # pragma: no cover - never entered
        waited = time.monotonic() - started
    assert POOL_TIMEOUT_SECONDS * 0.8 <= waited < POOL_TIMEOUT_SECONDS + 1.0
    assert transaction_open() is False


@pytest.mark.tid("T-ARC-06")
def test_t_arc_06_pool_holds_one_connection_and_no_overflow(engine: Engine) -> None:
    pool = engine.pool
    assert pool.size() == 1  # type: ignore[attr-defined]
    assert pool._max_overflow == 0  # type: ignore[attr-defined]
    assert pool.timeout() == POOL_TIMEOUT_SECONDS  # type: ignore[attr-defined]
    assert pool._pre_ping is True


def test_a_fresh_password_is_fetched_for_every_new_connection(
    engine: Engine, password: PasswordCounter
) -> None:
    """06 §2.5: the IAM token is checked only at connect, so each connect gets a new one."""
    with engine.connect() as conn:
        first_pid = conn.execute(text("SELECT pg_backend_pid()")).scalar_one()
    with engine.connect() as conn:
        assert conn.execute(text("SELECT pg_backend_pid()")).scalar_one() == first_pid
    assert password.calls == 1  # pooled: no new connection, no new token

    engine.dispose()  # what the SnapStart after-restore hook does (06 B-R2)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT pg_backend_pid()")).scalar_one() != first_pid
    assert password.calls == 2


def test_two_threads_share_the_pool_one_at_a_time(engine: Engine, uow: UnitOfWork) -> None:
    """Pool of 1: a second thread waits up to pool_timeout, then gets the connection back."""
    release = threading.Event()
    held = threading.Event()

    def holder() -> None:
        with uow.transaction() as tx:
            tx.session.execute(text("SELECT 1"))
            held.set()
            release.wait(5)

    thread = threading.Thread(target=holder)
    thread.start()
    assert held.wait(5)
    timer = threading.Timer(0.2, release.set)
    timer.start()
    with uow.transaction() as tx:  # waits ~0.2 s, inside the 1 s pool_timeout
        tx.session.execute(text("INSERT INTO public.scratch VALUES (9, 'z')"))
    thread.join(5)
    assert count(uow) == 1

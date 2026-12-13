"""Unit of Work: one service method, one transaction (06 §2.2, B-4).

* ``transaction()`` commits when the block exits normally and rolls back on any exception.
* ``read()`` is a read-only transaction that is never committed; a commit inside it raises.
* ``run(work)`` is ``transaction()`` with one retry on a serialization failure or a deadlock (05 §6:
  SQLSTATE 40001, 40P01). A lock timeout (55P03) is not retried. ``work`` may run twice, so it must
  not have effects outside the database.
* While one is open, the domain flag is set, so a Stripe write raises ``WriteInTransaction``.
* A second transaction in the same context raises at once: with a pool of 1 it would otherwise wait
  ``pool_timeout`` for its own connection (B-R3).
* A server that cannot be reached when the transaction opens raises ``DatabaseUnavailable`` (503,
  06 §2.6). A pool timeout stays a ``TimeoutError``: it means two checkouts in one request, a bug.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from sqlalchemy import event, text
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.domain.errors import DatabaseUnavailable
from app.domain.transaction import mark_transaction_open, transaction_open

RETRIED_SQLSTATES = frozenset({"40001", "40P01"})


class NestedTransactionError(RuntimeError):
    """A Unit of Work transaction was opened while another is open in this context."""

    def __init__(self) -> None:
        super().__init__("one transaction per service call: a nested transaction is not allowed")


class CommitInReadError(RuntimeError):
    """``commit()`` inside ``read()``: the next statement would run in a writable transaction."""

    def __init__(self) -> None:
        super().__init__("read() is read-only: it is never committed")


def _refuse_commit(session: Session) -> None:
    raise CommitInReadError


@dataclass(frozen=True)
class Transaction:
    """What a service sees inside a transaction. Repositories are built on ``session``."""

    session: Session


def _check_out(session: Session) -> None:
    """Open the connection now, so a full pool or a dead server fails here, not mid-service."""
    try:
        session.connection()
    except OperationalError as error:
        raise DatabaseUnavailable from error


def sqlstate(error: BaseException) -> str | None:
    """The PostgreSQL SQLSTATE of a wrapped driver error, if any."""
    if isinstance(error, DBAPIError):
        code = getattr(error.orig, "sqlstate", None)
        return code if isinstance(code, str) else None
    return None


class UnitOfWork:
    """Owns sessions; services never create one themselves."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    @contextmanager
    def transaction(self) -> Iterator[Transaction]:
        if transaction_open():
            raise NestedTransactionError
        with mark_transaction_open(), self._sessions() as session, session.begin():
            _check_out(session)
            yield Transaction(session)

    @contextmanager
    def read(self) -> Iterator[Transaction]:
        if transaction_open():
            raise NestedTransactionError
        with mark_transaction_open(), self._sessions() as session:
            event.listen(session, "before_commit", _refuse_commit)
            try:
                _check_out(session)
                session.execute(text("SET TRANSACTION READ ONLY"))
                yield Transaction(session)
            finally:
                session.rollback()

    def run[T](self, work: Callable[[Transaction], T]) -> T:
        try:
            with self.transaction() as tx:
                return work(tx)
        except DBAPIError as error:
            if sqlstate(error) not in RETRIED_SQLSTATES:
                raise
        with self.transaction() as tx:
            return work(tx)

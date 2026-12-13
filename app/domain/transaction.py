"""Is a database transaction open in this context? (06 §2.2).

The Unit of Work marks its transactions; the Stripe adapter refuses a write while one is open,
because "charged before commit" is STR-8. It lives in the domain so both sides can import it
(06 §2.1).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_open: ContextVar[bool] = ContextVar("sabeel_transaction_open", default=False)


class WriteInTransaction(RuntimeError):
    """A Stripe write was attempted while a database transaction is open (06 §2.2, STR-8)."""

    def __init__(self, operation: str) -> None:
        self.operation = operation
        super().__init__(f"{operation}: no Stripe write while a database transaction is open")


def transaction_open() -> bool:
    """True while a Unit of Work transaction (read or write) is open in this context."""
    return _open.get()


@contextmanager
def mark_transaction_open() -> Iterator[None]:
    """Set the flag for the duration of the block; restored on exit, also after an error."""
    token = _open.set(True)
    try:
        yield
    finally:
        _open.reset(token)


def ensure_no_open_transaction(operation: str) -> None:
    """Raise :class:`WriteInTransaction` if a transaction is open."""
    if _open.get():
        raise WriteInTransaction(operation)

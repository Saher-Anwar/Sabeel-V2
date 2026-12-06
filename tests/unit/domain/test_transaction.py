"""The open-transaction flag that blocks Stripe writes inside a transaction (06 §2.2, T-ARC-05)."""

import pytest
from app.domain.transaction import (
    WriteInTransaction,
    ensure_no_open_transaction,
    mark_transaction_open,
    transaction_open,
)


@pytest.mark.tid("T-ARC-05")
def test_t_arc_05_a_write_inside_an_open_transaction_raises() -> None:
    with mark_transaction_open(), pytest.raises(WriteInTransaction, match="pi_create"):
        ensure_no_open_transaction("pi_create")


def test_no_transaction_no_error() -> None:
    assert transaction_open() is False
    ensure_no_open_transaction("pi_create")


def test_the_flag_is_reset_on_exit_even_after_an_error() -> None:
    def fail_inside() -> None:
        with mark_transaction_open():
            assert transaction_open() is True
            raise ZeroDivisionError

    with pytest.raises(ZeroDivisionError):
        fail_inside()
    assert transaction_open() is False


def test_nested_marks_restore_the_outer_state() -> None:
    with mark_transaction_open():
        with mark_transaction_open():
            assert transaction_open() is True
        assert transaction_open() is True
    assert transaction_open() is False

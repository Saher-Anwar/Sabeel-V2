"""Account isolation in the schema (05 §3, ADR-07): same-account FKs and one active account per
purpose (T-TEN-04, T-TEN-08). The worker-side halves (it never rewrites a stored ref, and it uses
the stored ref) are tested with the worker in M7."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

import pytest
from app.db.models import (
    AppUser,
    Dispute,
    DonationSchedule,
    PaymentAttempt,
    Product,
    ReceiptCounter,
    Refund,
    StripeAccount,
    StripeCustomer,
    StripeSubscription,
    TaxReceipt,
)
from app.db.uow import UnitOfWork
from app.domain.enums import (
    AttemptStatus,
    DisputeStatus,
    ReceiptType,
    RefundStatus,
    StripeAccountPurpose,
    StripeAccountStatus,
)
from psycopg import errors
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tests.factories import (
    make_payment_attempt,
    make_product,
    make_stripe_account,
    make_stripe_customer,
    make_subscription,
    make_user,
)

STRIPE_TIME = datetime(2026, 1, 10, tzinfo=UTC)


@dataclass(frozen=True)
class Side:
    """One account and the billing rows that live on it."""

    account: StripeAccount
    customer: StripeCustomer
    product: Product
    attempt: PaymentAttempt
    subscription: StripeSubscription


@dataclass(frozen=True)
class World:
    user: AppUser
    a: Side
    b: Side


def _side(session: Session, purpose: StripeAccountPurpose, user: AppUser) -> Side:
    account = make_stripe_account(session, purpose)
    customer = make_stripe_customer(session, account, user)
    product = make_product(session, account)
    attempt = make_payment_attempt(
        session, account, product=product, payer=user, status=AttemptStatus.SUCCEEDED
    )
    subscription = make_subscription(session, account, customer=customer, product=product)
    return Side(account, customer, product, attempt, subscription)


@pytest.fixture
def world(api: UnitOfWork) -> World:
    with api.transaction() as tx:
        user = make_user(tx.session)
        tx.session.add(ReceiptCounter(tax_year=2026))
        a = _side(tx.session, StripeAccountPurpose.DONATIONS, user)
        b = _side(tx.session, StripeAccountPurpose.MEMBERSHIP, user)
    return World(user, a, b)


def _refund(w: World, **link: object) -> Refund:
    return Refund(
        stripe_account_ref=w.a.account.id,
        stripe_refund_id="re_cross",
        stripe_charge_id="ch_cross",
        amount_minor=100,
        currency="cad",
        status=RefundStatus.SUCCEEDED,
        stripe_created_at=STRIPE_TIME,
        **link,
    )


def _dispute(w: World, **link: object) -> Dispute:
    return Dispute(
        stripe_account_ref=w.a.account.id,
        stripe_dispute_id="dp_cross",
        stripe_charge_id="ch_cross",
        amount_minor=100,
        currency="cad",
        status=DisputeStatus.NEEDS_RESPONSE,
        **link,
    )


def _attempt(w: World, **values: object) -> PaymentAttempt:
    return PaymentAttempt(
        stripe_account_ref=w.a.account.id,
        kind="donation",
        payer_app_user_id=w.user.id,
        amount_minor=500,
        currency="cad",
        idempotency_key=f"sbl:test:pi_create:cross-{len(values)}:0",
        stripe_request={},
        **values,
    )


def _subscription(w: World, **values: object) -> StripeSubscription:
    values.setdefault("stripe_customer_ref", w.a.customer.id)
    values.setdefault("product_id", w.a.product.id)
    return StripeSubscription(
        stripe_account_ref=w.a.account.id,
        kind="donation",
        origin="app",
        status="active",
        stripe_subscription_id="sub_cross",
        **values,
    )


# Each case builds a row on account A that points at one of account B's rows.
CROSS_ACCOUNT: dict[str, Callable[[World], object]] = {
    "fk_attempt_customer": lambda w: _attempt(
        w, product_id=w.a.product.id, stripe_customer_ref=w.b.customer.id
    ),
    "fk_attempt_product": lambda w: _attempt(w, product_id=w.b.product.id),
    "fk_subscription_customer": lambda w: _subscription(w, stripe_customer_ref=w.b.customer.id),
    "fk_subscription_product": lambda w: _subscription(w, product_id=w.b.product.id),
    "fk_subscription_attempt": lambda w: _subscription(w, created_from_attempt_id=w.b.attempt.id),
    "fk_refund_attempt": lambda w: _refund(w, payment_attempt_id=w.b.attempt.id),
    "fk_refund_subscription": lambda w: _refund(w, stripe_subscription_ref=w.b.subscription.id),
    "fk_dispute_attempt": lambda w: _dispute(w, payment_attempt_id=w.b.attempt.id),
    "fk_dispute_subscription": lambda w: _dispute(w, stripe_subscription_ref=w.b.subscription.id),
    "fk_donation_schedule_customer": lambda w: DonationSchedule(
        app_user_id=w.user.id,
        stripe_account_ref=w.a.account.id,
        stripe_customer_ref=w.b.customer.id,
        stripe_payment_method_id="pm_cross",
        amount_minor=1_000,
        currency="cad",
    ),
    "fk_receipt_attempt": lambda w: TaxReceipt(
        receipt_number="SBLL-2026-000001",
        type=ReceiptType.INDIVIDUAL,
        tax_year=2026,
        app_user_id=w.user.id,
        stripe_account_ref=w.a.account.id,
        payment_attempt_id=w.b.attempt.id,
        amount_minor=2_500,
        currency="cad",
        donor_name="Donor",
        donor_address="1 Main St",
    ),
}


def _insert(uow: UnitOfWork, row: object) -> None:
    with uow.transaction() as tx:
        tx.session.add(row)
        tx.session.flush()


def _violated(error: IntegrityError) -> tuple[object, str | None]:
    return type(error.orig), getattr(error.orig, "diag").constraint_name  # noqa: B009


@pytest.mark.tid("T-TEN-04")
@pytest.mark.parametrize("constraint", sorted(CROSS_ACCOUNT))
def test_t_ten_04_a_row_cannot_reference_another_accounts_row(
    api: UnitOfWork, world: World, constraint: str
) -> None:
    row = CROSS_ACCOUNT[constraint](world)
    with pytest.raises(IntegrityError) as caught:
        _insert(api, row)
    assert _violated(caught.value) == (errors.ForeignKeyViolation, constraint)


@pytest.mark.tid("T-TEN-04")
@pytest.mark.parametrize(
    ("model", "side_row", "constraints"),
    [
        (PaymentAttempt, "attempt", {"fk_attempt_product"}),
        (
            StripeSubscription,
            "subscription",
            {"fk_subscription_customer", "fk_subscription_product"},
        ),
    ],
)
def test_t_ten_04_a_row_cannot_move_to_another_account(
    api: UnitOfWork,
    world: World,
    model: type[PaymentAttempt] | type[StripeSubscription],
    side_row: str,
    constraints: set[str],
) -> None:
    row_id = getattr(world.a, side_row).id
    with pytest.raises(IntegrityError) as caught, api.transaction() as tx:
        tx.session.execute(
            update(model).where(model.id == row_id).values(stripe_account_ref=world.b.account.id)
        )
    kind, name = _violated(caught.value)
    assert kind is errors.ForeignKeyViolation
    assert name in constraints  # both links break; Postgres reports the first one it checks


# --- T-TEN-08 ------------------------------------------------------------------------------------


def _activate(session: Session, purpose: StripeAccountPurpose) -> StripeAccount:
    return make_stripe_account(session, purpose, status=StripeAccountStatus.ACTIVE)


@pytest.mark.tid("T-TEN-08")
def test_t_ten_08_a_second_active_account_for_a_purpose_is_rejected(api: UnitOfWork) -> None:
    with api.transaction() as tx:
        for purpose in StripeAccountPurpose:
            _activate(tx.session, purpose)  # one active per purpose is fine
        make_stripe_account(tx.session, StripeAccountPurpose.DONATIONS)  # pending: fine
    with pytest.raises(IntegrityError) as caught, api.transaction() as tx:
        _activate(tx.session, StripeAccountPurpose.DONATIONS)
    assert _violated(caught.value) == (errors.UniqueViolation, "uq_stripe_account_active_purpose")


@pytest.mark.tid("T-TEN-08")
def test_t_ten_08_an_account_can_be_replaced_after_deactivation(api: UnitOfWork) -> None:
    with api.transaction() as tx:
        old = _activate(tx.session, StripeAccountPurpose.SCHOOL)
    with api.transaction() as tx:
        tx.session.execute(
            update(StripeAccount)
            .where(StripeAccount.id == old.id)
            .values(status=StripeAccountStatus.DEACTIVATED, deactivated_at=STRIPE_TIME)
        )
        replacement = _activate(tx.session, StripeAccountPurpose.SCHOOL)
    assert replacement.status == StripeAccountStatus.ACTIVE

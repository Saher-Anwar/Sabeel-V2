"""Builders for test rows: ``make_user()``, ``make_stripe_account(purpose)``, ... (07 §2).

Each builder adds one ORM row to the session, flushes it and returns it; keyword arguments
override columns. The rule of CR-3 G-2: a builder of a Stripe-linked row has **no default
account**. The account is a required argument, so forgetting it is a ``TypeError`` and never a row
bound to the wrong Stripe account. Later milestones add builders next to these.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from app.db.models import (
    AppUser,
    MembershipApplication,
    PaymentAttempt,
    Product,
    StripeAccount,
    StripeCustomer,
    StripeSubscription,
)
from app.domain.enums import (
    AttemptKind,
    MembershipType,
    PriceMode,
    ProductStatus,
    ProductType,
    StripeAccountPurpose,
    StripeAccountStatus,
    SubscriptionKind,
    SubscriptionStatus,
)
from sqlalchemy.orm import Session

VERIFIED_AT = datetime(2026, 1, 1, tzinfo=UTC)


def _add[T](session: Session, row: T) -> T:
    session.add(row)
    session.flush()
    return row


def _hex() -> str:
    return uuid.uuid4().hex


def make_user(session: Session, **values: Any) -> AppUser:
    values.setdefault("email", f"user-{_hex()}@example.test")
    return _add(session, AppUser(**values))


def make_stripe_account(
    session: Session, purpose: StripeAccountPurpose, **values: Any
) -> StripeAccount:
    """A test-mode account; ``status=ACTIVE`` also sets the two verification times it needs."""
    values.setdefault("stripe_account_id", f"acct_{_hex()}")
    values.setdefault("livemode", False)
    values.setdefault("publishable_key", f"pk_test_{_hex()}")
    if values.get("status") == StripeAccountStatus.ACTIVE:
        values.setdefault("verified_at", VERIFIED_AT)
        values.setdefault("pk_verified_at", VERIFIED_AT)
    return _add(session, StripeAccount(purpose=purpose, **values))


def make_stripe_customer(
    session: Session, account: StripeAccount, user: AppUser, **values: Any
) -> StripeCustomer:
    values.setdefault("stripe_customer_id", f"cus_{_hex()}")
    values.setdefault("origin", "app")
    return _add(
        session, StripeCustomer(stripe_account_ref=account.id, app_user_id=user.id, **values)
    )


def make_product(session: Session, account: StripeAccount | None, **values: Any) -> Product:
    """A flexible donation product; pass ``account=None`` with ``type=PARTNER`` for a partner."""
    values.setdefault("type", ProductType.DONATION)
    values.setdefault("name", f"Product {_hex()[:8]}")
    values.setdefault("status", ProductStatus.ACTIVE)
    if values["type"] != ProductType.PARTNER:
        values.setdefault("price_mode", PriceMode.FLEXIBLE)
        values.setdefault("min_amount_minor", 500)
        values.setdefault("max_amount_minor", 100_000)
        values.setdefault("currency", "cad")
    else:
        values.setdefault("price_mode", PriceMode.FIXED)
    ref = account.id if account is not None else None
    return _add(session, Product(stripe_account_ref=ref, **values))


def make_payment_attempt(
    session: Session,
    account: StripeAccount,
    *,
    product: Product,
    payer: AppUser,
    **values: Any,
) -> PaymentAttempt:
    """A one-time donation attempt on ``product``, paid by ``payer``."""
    values.setdefault("kind", AttemptKind.DONATION)
    values.setdefault("amount_minor", 2_500)
    values.setdefault("currency", "cad")
    values.setdefault("idempotency_key", f"sbl:test:pi_create:{_hex()}:0")
    values.setdefault("stripe_request", {"amount": values["amount_minor"]})
    return _add(
        session,
        PaymentAttempt(
            stripe_account_ref=account.id,
            product_id=product.id,
            payer_app_user_id=payer.id,
            **values,
        ),
    )


def make_subscription(
    session: Session,
    account: StripeAccount,
    *,
    customer: StripeCustomer,
    product: Product,
    **values: Any,
) -> StripeSubscription:
    """A live donation subscription of ``customer`` on ``product``."""
    values.setdefault("kind", SubscriptionKind.DONATION)
    values.setdefault("status", SubscriptionStatus.ACTIVE)
    values.setdefault("origin", "app")
    values.setdefault("stripe_subscription_id", f"sub_{_hex()}")
    return _add(
        session,
        StripeSubscription(
            stripe_account_ref=account.id,
            stripe_customer_ref=customer.id,
            product_id=product.id,
            **values,
        ),
    )


def make_membership_application(
    session: Session, user: AppUser, **values: Any
) -> MembershipApplication:
    values.setdefault("membership_type", MembershipType.MEMBER)
    return _add(session, MembershipApplication(app_user_id=user.id, **values))

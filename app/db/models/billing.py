"""Stripe registry, mirrors and outbox (05 DBML, TableGroup ``billing``)."""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import (
    Base,
    created_at,
    pg_enum,
    updated_at,
    uuid_pk,
    version_column,
    versioned,
)
from app.domain.enums import (
    AttemptKind,
    AttemptStatus,
    BillingInterval,
    DisputeStatus,
    OutboxStatus,
    RefundStatus,
    StripeAccountPurpose,
    StripeAccountStatus,
    StripeEventStatus,
    SubscriptionKind,
    SubscriptionStatus,
)


class StripeAccount(Base):
    __tablename__ = "stripe_account"
    __table_args__ = (
        UniqueConstraint("stripe_account_id", "livemode", name="uq_stripe_account_acct"),
        Index(
            "uq_stripe_account_active_purpose",
            "purpose",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        CheckConstraint("stripe_account_id ~ '^acct_[A-Za-z0-9]+$'", name="ck_stripe_account_id"),
        CheckConstraint(
            "publishable_key ~ CASE WHEN livemode THEN '^pk_live_[A-Za-z0-9]+$' ELSE"
            " '^pk_test_[A-Za-z0-9]+$' END",
            name="ck_stripe_account_pk_mode",
        ),
        CheckConstraint(
            "status <> 'active' OR (verified_at IS NOT NULL AND pk_verified_at IS NOT NULL)",
            name="ck_stripe_account_active_verified",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    stripe_account_id: Mapped[str] = mapped_column(String(255))
    livemode: Mapped[bool] = mapped_column(Boolean)
    purpose: Mapped[StripeAccountPurpose] = mapped_column(pg_enum(StripeAccountPurpose))
    publishable_key: Mapped[str] = mapped_column(String(255))
    status: Mapped[StripeAccountStatus] = mapped_column(
        pg_enum(StripeAccountStatus), server_default="pending"
    )
    status_reason: Mapped[str | None] = mapped_column(String(64))
    consecutive_health_failures: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pk_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class StripeAccountIgnored(Base):
    __tablename__ = "stripe_account_ignored"
    __table_args__ = (
        UniqueConstraint("stripe_account_id", "livemode", name="uq_stripe_account_ignored_acct"),
        CheckConstraint(
            "stripe_account_id ~ '^acct_[A-Za-z0-9]+$'", name="ck_stripe_account_ignored_id"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    stripe_account_id: Mapped[str] = mapped_column(String(255))
    livemode: Mapped[bool] = mapped_column(Boolean)
    label: Mapped[str] = mapped_column(String(100))
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at()


class StripeCustomer(Base):
    __tablename__ = "stripe_customer"
    __table_args__ = (
        UniqueConstraint("stripe_account_ref", "app_user_id", name="uq_stripe_customer_user"),
        UniqueConstraint("stripe_account_ref", "stripe_customer_id", name="uq_stripe_customer_id"),
        UniqueConstraint("id", "stripe_account_ref", name="uq_stripe_customer_id_account"),
        Index("ix_stripe_customer_app_user", "app_user_id"),
        Index("ix_stripe_customer_account", "stripe_account_ref"),
        CheckConstraint("origin IN ('app','external')", name="ck_stripe_customer_origin"),
        CheckConstraint(
            "origin = 'external' OR app_user_id IS NOT NULL", name="ck_stripe_customer_user"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    stripe_account_ref: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.stripe_account.id", ondelete="RESTRICT")
    )
    app_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    stripe_customer_id: Mapped[str | None] = mapped_column(String(255))
    origin: Mapped[str] = mapped_column(String(16))
    idempotency_key: Mapped[str | None] = mapped_column(String(255), unique=True)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class PaymentAttempt(Base):
    __tablename__ = "payment_attempt"
    __table_args__ = (
        ForeignKeyConstraint(
            ["product_id", "stripe_account_ref"],
            ["app.product.id", "app.product.stripe_account_ref"],
            name="fk_attempt_product",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["stripe_customer_ref", "stripe_account_ref"],
            ["app.stripe_customer.id", "app.stripe_customer.stripe_account_ref"],
            name="fk_attempt_customer",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("stripe_account_ref", "stripe_checkout_session_id", name="uq_attempt_cs"),
        UniqueConstraint("stripe_account_ref", "stripe_payment_intent_id", name="uq_attempt_pi"),
        UniqueConstraint("stripe_account_ref", "stripe_setup_intent_id", name="uq_attempt_seti"),
        Index("ix_attempt_charge", "stripe_account_ref", "stripe_charge_id"),
        UniqueConstraint("id", "stripe_account_ref", name="uq_attempt_id_account"),
        Index(
            "uq_attempt_live_book_fee",
            "book_fee_id",
            unique=True,
            postgresql_where=text(
                "status IN ('pending', 'open', 'requires_action', 'processing', 'succeeded')"
            ),
        ),
        Index(
            "uq_attempt_live_schedule_item",
            "donation_schedule_item_id",
            unique=True,
            postgresql_where=text(
                "status IN ('pending', 'open', 'requires_action', 'processing', 'succeeded')"
            ),
        ),
        Index(
            "uq_attempt_live_product",
            "product_id",
            "payer_app_user_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'open', 'requires_action', 'processing')"),
        ),
        Index("ix_attempt_application", "student_application_id"),
        Index("ix_attempt_book_fee", "book_fee_id"),
        Index("ix_attempt_schedule_item", "donation_schedule_item_id"),
        Index("ix_attempt_product", "product_id"),
        Index("ix_attempt_schedule", "donation_schedule_id"),
        Index("ix_attempt_payer", "payer_app_user_id", "created_at"),
        Index("ix_attempt_customer", "stripe_customer_ref"),
        Index("ix_attempt_status", "status", "updated_at"),
        Index("ix_attempt_account", "stripe_account_ref"),
        CheckConstraint(
            "num_nonnulls(book_fee_id, donation_schedule_item_id, donation_schedule_id,"
            " product_id, student_application_id) = 1",
            name="ck_attempt_one_subject",
        ),
        CheckConstraint(
            "kind NOT IN ('book_fee_offsession','book_fee_checkout') OR book_fee_id IS NOT NULL",
            name="ck_attempt_book_fee",
        ),
        CheckConstraint(
            "kind <> 'scheduled_donation' OR donation_schedule_item_id IS NOT NULL",
            name="ck_attempt_schedule_item",
        ),
        CheckConstraint(
            "kind NOT IN ('donation','donation_subscription','membership_subscription') OR"
            " product_id IS NOT NULL",
            name="ck_attempt_product",
        ),
        CheckConstraint(
            "kind <> 'setup' OR student_application_id IS NOT NULL OR donation_schedule_id"
            " IS NOT NULL",
            name="ck_attempt_setup_subject",
        ),
        CheckConstraint(
            "(kind = 'setup') = (amount_minor IS NULL)", name="ck_attempt_amount_setup"
        ),
        CheckConstraint(
            "(payer_app_user_id IS NULL) = (guest_email IS NOT NULL)",
            name="ck_attempt_payer_or_guest",
        ),
        CheckConstraint(
            "guest_email IS NULL OR kind = 'donation'", name="ck_attempt_guest_one_time"
        ),
        CheckConstraint(
            "guest_email IS NULL OR guest_email = lower(guest_email)", name="ck_attempt_guest_email"
        ),
        CheckConstraint(
            "guest_locale IS NULL OR (guest_email IS NOT NULL AND guest_locale IN ('en','ar'))",
            name="ck_attempt_guest_locale",
        ),
        CheckConstraint(
            "amount_minor IS NULL OR (amount_minor > 0 AND currency = 'cad')",
            name="ck_attempt_amount",
        ),
        CheckConstraint(
            "amount_received_minor >= 0 AND amount_refunded_minor >= 0 AND"
            " amount_refunded_minor <= amount_received_minor",
            name="ck_attempt_counters",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    stripe_account_ref: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.stripe_account.id", ondelete="RESTRICT")
    )
    kind: Mapped[AttemptKind] = mapped_column(pg_enum(AttemptKind))
    book_fee_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.book_fee.id", ondelete="RESTRICT", name="fk_attempt_book_fee")
    )
    donation_schedule_item_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.donation_schedule_item.id", ondelete="RESTRICT")
    )
    donation_schedule_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.donation_schedule.id", ondelete="RESTRICT")
    )
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    student_application_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey(
            "app.student_application.id", ondelete="RESTRICT", name="fk_attempt_application"
        ),
    )
    payer_app_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    guest_email: Mapped[str | None] = mapped_column(String(320))
    guest_locale: Mapped[str | None] = mapped_column(String(8))
    stripe_customer_ref: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    status: Mapped[AttemptStatus] = mapped_column(pg_enum(AttemptStatus), server_default="pending")
    amount_minor: Mapped[int | None] = mapped_column(BigInteger)
    currency: Mapped[str | None] = mapped_column(CHAR(3))
    amount_received_minor: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    amount_refunded_minor: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    idempotency_key: Mapped[str] = mapped_column(String(255), unique=True)
    key_generation: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    stripe_request: Mapped[dict[str, Any]] = mapped_column(JSONB)
    stripe_checkout_session_id: Mapped[str | None] = mapped_column(String(255))
    stripe_payment_intent_id: Mapped[str | None] = mapped_column(String(255))
    stripe_setup_intent_id: Mapped[str | None] = mapped_column(String(255))
    stripe_charge_id: Mapped[str | None] = mapped_column(String(255))
    stripe_payment_method_id: Mapped[str | None] = mapped_column(String(255))
    last_error_code: Mapped[str | None] = mapped_column(String(64))
    last_decline_code: Mapped[str | None] = mapped_column(String(64))
    needs_review: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    review_reason: Mapped[str | None] = mapped_column(String(64))
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    correlation_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class StripeSubscription(Base):
    __tablename__ = "stripe_subscription"
    __table_args__ = (
        ForeignKeyConstraint(
            ["stripe_customer_ref", "stripe_account_ref"],
            ["app.stripe_customer.id", "app.stripe_customer.stripe_account_ref"],
            name="fk_subscription_customer",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["product_id", "stripe_account_ref"],
            ["app.product.id", "app.product.stripe_account_ref"],
            name="fk_subscription_product",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["created_from_attempt_id", "stripe_account_ref"],
            ["app.payment_attempt.id", "app.payment_attempt.stripe_account_ref"],
            name="fk_subscription_attempt",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "stripe_account_ref", "stripe_subscription_id", name="uq_subscription_stripe_id"
        ),
        UniqueConstraint("id", "stripe_account_ref", name="uq_subscription_id_account"),
        Index(
            "uq_subscription_live_enrollment",
            "enrollment_id",
            unique=True,
            postgresql_where=text("status NOT IN ('canceled', 'incomplete_expired')"),
        ),
        Index(
            "uq_subscription_live_membership",
            "stripe_customer_ref",
            unique=True,
            postgresql_where=text(
                "kind = 'membership' AND status NOT IN ('canceled', 'incomplete_expired')"
            ),
        ),
        Index(
            "ix_subscription_scheduled",
            "status",
            "start_on",
            postgresql_where=text("status = 'scheduled'"),
        ),
        Index("ix_subscription_kind_status", "kind", "status"),
        Index("ix_subscription_product", "product_id"),
        Index("ix_subscription_enrollment", "enrollment_id"),
        Index("ix_subscription_customer", "stripe_customer_ref"),
        Index("ix_subscription_discount", "applied_discount_id"),
        Index("ix_subscription_attempt", "created_from_attempt_id"),
        Index("ix_subscription_account", "stripe_account_ref"),
        CheckConstraint(
            "(kind = 'tuition') = (enrollment_id IS NOT NULL)",
            name="ck_subscription_tuition_enrollment",
        ),
        CheckConstraint(
            "kind = 'tuition' OR applied_discount_id IS NULL",
            name="ck_subscription_discount_tuition",
        ),
        CheckConstraint(
            "kind = 'tuition' OR product_id IS NOT NULL OR origin = 'external'",
            name="ck_subscription_product",
        ),
        CheckConstraint("origin IN ('app','external')", name="ck_subscription_origin"),
        CheckConstraint(
            "status IN ('scheduled','creating','canceled') OR stripe_subscription_id IS NOT NULL",
            name="ck_subscription_stripe_id",
        ),
        CheckConstraint(
            "status <> 'scheduled' OR start_on IS NOT NULL", name="ck_subscription_start_on"
        ),
        CheckConstraint("discount_percent BETWEEN 0 AND 100", name="ck_subscription_discount"),
        CheckConstraint(
            "amount_minor IS NULL OR (amount_minor >= 0 AND currency = 'cad')",
            name="ck_subscription_amount",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    stripe_account_ref: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.stripe_account.id", ondelete="RESTRICT")
    )
    kind: Mapped[SubscriptionKind] = mapped_column(pg_enum(SubscriptionKind))
    stripe_customer_ref: Mapped[uuid.UUID] = mapped_column(Uuid)
    enrollment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("app.enrollment.id", ondelete="RESTRICT", name="fk_subscription_enrollment"),
    )
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    origin: Mapped[str] = mapped_column(String(16))
    status: Mapped[SubscriptionStatus] = mapped_column(pg_enum(SubscriptionStatus))
    stripe_status: Mapped[str | None] = mapped_column(String(32))
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(255))
    amount_minor: Mapped[int | None] = mapped_column(BigInteger)
    currency: Mapped[str | None] = mapped_column(CHAR(3))
    billing_interval: Mapped[BillingInterval | None] = mapped_column(pg_enum(BillingInterval))
    applied_discount_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.discount.id", ondelete="RESTRICT", name="fk_subscription_discount")
    )
    discount_percent: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    stripe_coupon_id: Mapped[str | None] = mapped_column(String(255))
    start_on: Mapped[date | None] = mapped_column(Date)
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    latest_invoice_id: Mapped[str | None] = mapped_column(String(255))
    last_paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    idempotency_key: Mapped[str | None] = mapped_column(String(255), unique=True)
    created_from_attempt_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    correlation_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class Refund(Base):
    __tablename__ = "refund"
    __table_args__ = (
        ForeignKeyConstraint(
            ["payment_attempt_id", "stripe_account_ref"],
            ["app.payment_attempt.id", "app.payment_attempt.stripe_account_ref"],
            name="fk_refund_attempt",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["stripe_subscription_ref", "stripe_account_ref"],
            ["app.stripe_subscription.id", "app.stripe_subscription.stripe_account_ref"],
            name="fk_refund_subscription",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("stripe_account_ref", "stripe_refund_id", name="uq_refund_stripe_id"),
        Index("ix_refund_charge", "stripe_account_ref", "stripe_charge_id"),
        Index("ix_refund_attempt", "payment_attempt_id"),
        Index("ix_refund_subscription", "stripe_subscription_ref"),
        Index("ix_refund_account", "stripe_account_ref"),
        CheckConstraint("amount_minor > 0 AND currency = 'cad'", name="ck_refund_amount"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    stripe_account_ref: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.stripe_account.id", ondelete="RESTRICT")
    )
    stripe_refund_id: Mapped[str] = mapped_column(String(255))
    stripe_charge_id: Mapped[str] = mapped_column(String(255))
    payment_attempt_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    stripe_subscription_ref: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(CHAR(3))
    status: Mapped[RefundStatus] = mapped_column(pg_enum(RefundStatus))
    reason: Mapped[str | None] = mapped_column(String(64))
    failure_reason: Mapped[str | None] = mapped_column(String(64))
    stripe_created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class Dispute(Base):
    __tablename__ = "dispute"
    __table_args__ = (
        ForeignKeyConstraint(
            ["payment_attempt_id", "stripe_account_ref"],
            ["app.payment_attempt.id", "app.payment_attempt.stripe_account_ref"],
            name="fk_dispute_attempt",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["stripe_subscription_ref", "stripe_account_ref"],
            ["app.stripe_subscription.id", "app.stripe_subscription.stripe_account_ref"],
            name="fk_dispute_subscription",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("stripe_account_ref", "stripe_dispute_id", name="uq_dispute_stripe_id"),
        Index("ix_dispute_attempt", "payment_attempt_id"),
        Index("ix_dispute_subscription", "stripe_subscription_ref"),
        Index("ix_dispute_account", "stripe_account_ref"),
        CheckConstraint("amount_minor > 0 AND currency = 'cad'", name="ck_dispute_amount"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    stripe_account_ref: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.stripe_account.id", ondelete="RESTRICT")
    )
    stripe_dispute_id: Mapped[str] = mapped_column(String(255))
    stripe_charge_id: Mapped[str] = mapped_column(String(255))
    payment_attempt_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    stripe_subscription_ref: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(CHAR(3))
    status: Mapped[DisputeStatus] = mapped_column(pg_enum(DisputeStatus))
    stripe_status_raw: Mapped[str | None] = mapped_column(String(32))
    reason: Mapped[str | None] = mapped_column(String(64))
    evidence_due_by: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class StripeEvent(Base):
    __tablename__ = "stripe_event"
    __table_args__ = (
        Index("ix_stripe_event_object", "stripe_account_ref", "related_object_id"),
        Index("ix_stripe_event_status", "status", "received_at"),
        CheckConstraint(
            "source IN ('webhook','reconcile','replay')", name="ck_stripe_event_source"
        ),
        CheckConstraint(
            "status::text LIKE 'rejected_%' OR stripe_account_ref IS NOT NULL",
            name="ck_stripe_event_account",
        ),
    )

    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    stripe_account_ref: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.stripe_account.id", ondelete="RESTRICT")
    )
    context: Mapped[str | None] = mapped_column(String(255))
    livemode: Mapped[bool] = mapped_column(Boolean)
    type: Mapped[str] = mapped_column(String(255))
    related_object_type: Mapped[str | None] = mapped_column(String(255))
    related_object_id: Mapped[str | None] = mapped_column(String(255))
    source: Mapped[str] = mapped_column(String(16))
    status: Mapped[StripeEventStatus] = mapped_column(
        pg_enum(StripeEventStatus), server_default="received"
    )
    attempts: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    last_error: Mapped[str | None] = mapped_column(String(255))
    notification: Mapped[dict[str, Any]] = mapped_column(JSONB)
    correlation_id: Mapped[str | None] = mapped_column(String(64))
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Outbox(Base):
    __tablename__ = "outbox"
    __table_args__ = (
        Index(
            "ix_outbox_due",
            "status",
            "next_attempt_at",
            postgresql_where=text("status IN ('pending', 'sending')"),
        ),
        Index("ix_outbox_aggregate", "aggregate_type", "aggregate_id"),
        Index("ix_outbox_creator", "created_by", "created_at"),
        Index("ix_outbox_source_event", "source_event_id"),
        Index("ix_outbox_account_status", "stripe_account_ref", "status"),
        Index("ix_outbox_account", "stripe_account_ref"),
        CheckConstraint("kind IN ('stripe_call','domain')", name="ck_outbox_kind"),
        CheckConstraint(
            "(kind = 'stripe_call') = (idempotency_key IS NOT NULL AND stripe_account_ref"
            " IS NOT NULL)",
            name="ck_outbox_stripe_call",
        ),
        CheckConstraint("(status = 'done') = (done_at IS NOT NULL)", name="ck_outbox_done"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    stripe_account_ref: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.stripe_account.id", ondelete="RESTRICT")
    )
    kind: Mapped[str] = mapped_column(String(16))
    op: Mapped[str] = mapped_column(String(32))
    dedupe_key: Mapped[str] = mapped_column(String(255), unique=True)
    group_key: Mapped[str] = mapped_column(String(128))
    aggregate_type: Mapped[str] = mapped_column(String(32))
    aggregate_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    idempotency_key: Mapped[str | None] = mapped_column(String(255), unique=True)
    key_generation: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    status: Mapped[OutboxStatus] = mapped_column(pg_enum(OutboxStatus), server_default="pending")
    attempts: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(255))
    problem: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    result_stripe_id: Mapped[str | None] = mapped_column(String(255))
    source_event_id: Mapped[str | None] = mapped_column(
        String(255), ForeignKey("app.stripe_event.id", ondelete="SET NULL")
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    correlation_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at()
    enqueued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReconciliationFinding(Base):
    __tablename__ = "reconciliation_finding"
    __table_args__ = (
        Index("ix_finding_account_run", "stripe_account_ref", "run_date"),
        Index("ix_finding_open", "resolved_at", postgresql_where=text("resolved_at IS NULL")),
        CheckConstraint("action IN ('auto_fixed','alerted')", name="ck_finding_action"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    run_date: Mapped[date] = mapped_column(Date)
    stripe_account_ref: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.stripe_account.id", ondelete="RESTRICT")
    )
    check_code: Mapped[str] = mapped_column(String(8))
    object_type: Mapped[str | None] = mapped_column(String(32))
    stripe_object_id: Mapped[str | None] = mapped_column(String(255))
    local_ref: Mapped[str | None] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(16))
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created_at()
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )

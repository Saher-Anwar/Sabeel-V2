"""Donations, membership and catalogue (05 DBML, TableGroup ``org``)."""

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
    Integer,
    PrimaryKeyConstraint,
    Sequence,
    SmallInteger,
    String,
    Text,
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
    Audience,
    BillingInterval,
    MembershipApplicationStatus,
    MembershipStatus,
    MembershipType,
    PriceMode,
    ProductStatus,
    ProductType,
    ReceiptStatus,
    ReceiptType,
    RequestStatus,
    ScheduleItemStatus,
    ScheduleStatus,
    StripeSyncStatus,
)


class Category(Base):
    __tablename__ = "category"
    __table_args__ = (Index("uq_category_name", text("lower(name)"), unique=True),)

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(100))
    banner_media_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.media_object.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class Partner(Base):
    __tablename__ = "partner"

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(200))
    website_url: Mapped[str | None] = mapped_column(String(500))
    logo_media_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.media_object.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class Product(Base):
    __tablename__ = "product"
    __table_args__ = (
        UniqueConstraint("stripe_account_ref", "stripe_product_id", name="uq_product_stripe_id"),
        UniqueConstraint("id", "stripe_account_ref", name="uq_product_id_account"),
        Index(
            "uq_product_active_membership",
            "type",
            unique=True,
            postgresql_where=text("type = 'membership' AND status = 'active'"),
        ),
        Index("ix_product_list", "status", "type", "created_at"),
        Index("ix_product_category", "category_id"),
        CheckConstraint(
            "(type = 'partner') = (stripe_account_ref IS NULL)", name="ck_product_stripe_account"
        ),
        CheckConstraint("type = 'partner' OR currency = 'cad'", name="ck_product_currency"),
        CheckConstraint(
            "price_mode <> 'fixed' OR type = 'partner' OR price_minor > 0",
            name="ck_product_fixed_price",
        ),
        CheckConstraint(
            "price_mode <> 'flexible' OR (min_amount_minor > 0 AND max_amount_minor >="
            " min_amount_minor)",
            name="ck_product_flexible_bounds",
        ),
        CheckConstraint(
            "type <> 'membership' OR (price_mode = 'fixed' AND billing_interval <> 'one_time')",
            name="ck_product_membership",
        ),
        CheckConstraint("goal_minor IS NULL OR goal_minor > 0", name="ck_product_goal"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    type: Mapped[ProductType] = mapped_column(pg_enum(ProductType))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(String(1000))
    long_description: Mapped[str | None] = mapped_column(Text)
    banner_media_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.media_object.id", ondelete="SET NULL")
    )
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.category.id", ondelete="RESTRICT")
    )
    featured: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    visibility: Mapped[Audience] = mapped_column(pg_enum(Audience), server_default="public")
    status: Mapped[ProductStatus] = mapped_column(pg_enum(ProductStatus), server_default="draft")
    stripe_account_ref: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.stripe_account.id", ondelete="RESTRICT")
    )
    stripe_product_id: Mapped[str | None] = mapped_column(String(255))
    stripe_price_id: Mapped[str | None] = mapped_column(String(255))
    price_mode: Mapped[PriceMode] = mapped_column(pg_enum(PriceMode))
    price_minor: Mapped[int | None] = mapped_column(BigInteger)
    min_amount_minor: Mapped[int | None] = mapped_column(BigInteger)
    max_amount_minor: Mapped[int | None] = mapped_column(BigInteger)
    currency: Mapped[str | None] = mapped_column(CHAR(3))
    billing_interval: Mapped[BillingInterval] = mapped_column(
        pg_enum(BillingInterval), server_default="one_time"
    )
    goal_minor: Mapped[int | None] = mapped_column(BigInteger)
    close_on_goal: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    stripe_sync_status: Mapped[StripeSyncStatus] = mapped_column(
        pg_enum(StripeSyncStatus), server_default="pending"
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class ProductPartner(Base):
    __tablename__ = "product_partner"
    __table_args__ = (
        PrimaryKeyConstraint("product_id", "partner_id"),
        Index("ix_product_partner_partner", "partner_id"),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.product.id", ondelete="CASCADE")
    )
    partner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.partner.id", ondelete="RESTRICT")
    )


class MembershipApplication(Base):
    __tablename__ = "membership_application"
    __table_args__ = (
        Index(
            "uq_membership_application_open",
            "app_user_id",
            unique=True,
            postgresql_where=text("status IN ('submitted', 'pending_payment')"),
        ),
        Index("ix_membership_application_user", "app_user_id", "submitted_at"),
        Index("ix_membership_application_status", "status", "submitted_at"),
        CheckConstraint(
            "jsonb_typeof(reference_answers) = 'array' AND jsonb_typeof(dependant_answers)"
            " = 'array'",
            name="ck_membership_application_json",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    app_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    membership_type: Mapped[MembershipType] = mapped_column(pg_enum(MembershipType))
    status: Mapped[MembershipApplicationStatus] = mapped_column(
        pg_enum(MembershipApplicationStatus), server_default="submitted"
    )
    reference_answers: Mapped[list[Any]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    dependant_answers: Mapped[list[Any]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    decision_reason: Mapped[str | None] = mapped_column(String(1000))
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


# Member codes SBLL<NAME><YY><n> take n from this sequence; gaps are allowed (05 §6, DM-7).
MEMBERSHIP_NUMBER_SEQ = Sequence("membership_number_seq", metadata=Base.metadata)


class Membership(Base):
    __tablename__ = "membership"
    __table_args__ = (
        Index("ix_membership_status", "status", "ends_on"),
        Index("ix_membership_user", "app_user_id"),
        Index("ix_membership_application", "source_application_id"),
        Index(
            "uq_membership_current",
            "app_user_id",
            unique=True,
            postgresql_where=text("status <> 'ended'"),
        ),
        CheckConstraint(
            "membership_code ~ '^SBLL[A-Z]{2,}[0-9]{2}[0-9]{5,}$'", name="ck_membership_code"
        ),
        CheckConstraint("ends_on IS NULL OR ends_on >= started_on", name="ck_membership_dates"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    app_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    membership_code: Mapped[str] = mapped_column(String(32), unique=True)
    membership_type: Mapped[MembershipType] = mapped_column(pg_enum(MembershipType))
    status: Mapped[MembershipStatus] = mapped_column(pg_enum(MembershipStatus))
    stripe_subscription_ref: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.stripe_subscription.id", ondelete="RESTRICT"), unique=True
    )
    source_application_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.membership_application.id", ondelete="RESTRICT")
    )
    started_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class SubscriptionCancellationRequest(Base):
    __tablename__ = "subscription_cancellation_request"
    __table_args__ = (
        Index(
            "uq_sub_cancellation_pending",
            "stripe_subscription_ref",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index("ix_sub_cancellation_user", "app_user_id", "requested_at"),
        Index("ix_sub_cancellation_status", "status", "requested_at"),
        Index("ix_sub_cancellation_subscription", "stripe_subscription_ref"),
        CheckConstraint(
            "(status = 'pending') = (decided_at IS NULL)", name="ck_sub_cancellation_decided"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    app_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    stripe_subscription_ref: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.stripe_subscription.id", ondelete="RESTRICT")
    )
    status: Mapped[RequestStatus] = mapped_column(pg_enum(RequestStatus), server_default="pending")
    reason: Mapped[str | None] = mapped_column(String(1000))
    decision_reason: Mapped[str | None] = mapped_column(String(1000))
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class DonationSchedule(Base):
    __tablename__ = "donation_schedule"
    __table_args__ = (
        ForeignKeyConstraint(
            ["stripe_customer_ref", "stripe_account_ref"],
            ["app.stripe_customer.id", "app.stripe_customer.stripe_account_ref"],
            name="fk_donation_schedule_customer",
            ondelete="RESTRICT",
        ),
        Index("ix_donation_schedule_user", "app_user_id", "created_at"),
        Index("ix_donation_schedule_customer", "stripe_customer_ref"),
        Index("ix_donation_schedule_account", "stripe_account_ref"),
        CheckConstraint(
            "amount_minor > 0 AND currency = 'cad'", name="ck_donation_schedule_amount"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    app_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    stripe_account_ref: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.stripe_account.id", ondelete="RESTRICT")
    )
    stripe_customer_ref: Mapped[uuid.UUID] = mapped_column(Uuid)
    stripe_payment_method_id: Mapped[str] = mapped_column(String(255))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(CHAR(3))
    status: Mapped[ScheduleStatus] = mapped_column(pg_enum(ScheduleStatus), server_default="active")
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class DonationScheduleItem(Base):
    __tablename__ = "donation_schedule_item"
    __table_args__ = (
        UniqueConstraint("donation_schedule_id", "due_on", name="uq_schedule_item_day"),
        Index("ix_schedule_item_due", "due_on", postgresql_where=text("status = 'pending'")),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    donation_schedule_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.donation_schedule.id", ondelete="RESTRICT")
    )
    due_on: Mapped[date] = mapped_column(Date)
    status: Mapped[ScheduleItemStatus] = mapped_column(
        pg_enum(ScheduleItemStatus), server_default="pending"
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class TaxReceipt(Base):
    __tablename__ = "tax_receipt"
    __table_args__ = (
        ForeignKeyConstraint(
            ["payment_attempt_id", "stripe_account_ref"],
            ["app.payment_attempt.id", "app.payment_attempt.stripe_account_ref"],
            name="fk_receipt_attempt",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_receipt_attempt",
            "payment_attempt_id",
            unique=True,
            postgresql_where=text("status = 'issued'"),
        ),
        Index(
            "uq_receipt_invoice",
            "stripe_account_ref",
            "stripe_invoice_id",
            unique=True,
            postgresql_where=text("status = 'issued'"),
        ),
        UniqueConstraint("id", "type", "app_user_id", "tax_year", name="uq_receipt_aggregate_key"),
        Index("ix_receipt_user_year", "app_user_id", "tax_year"),
        Index("ix_receipt_attempt", "payment_attempt_id"),
        Index("ix_receipt_account_invoice", "stripe_account_ref", "stripe_invoice_id"),
        Index(
            "uq_receipt_aggregate_issued",
            "app_user_id",
            "tax_year",
            "type",
            unique=True,
            postgresql_where=text("type = 'aggregate' AND status = 'issued'"),
        ),
        Index("ix_receipt_replaces", "replaces_receipt_id"),
        CheckConstraint("amount_minor > 0 AND currency = 'cad'", name="ck_receipt_amount"),
        CheckConstraint(
            "type = 'aggregate' OR num_nonnulls(payment_attempt_id, stripe_invoice_id) = 1",
            name="ck_receipt_source",
        ),
        CheckConstraint(
            "type = 'individual' OR (payment_attempt_id IS NULL AND stripe_invoice_id IS NULL)",
            name="ck_receipt_aggregate_source",
        ),
        CheckConstraint("(status = 'voided') = (voided_at IS NOT NULL)", name="ck_receipt_voided"),
        CheckConstraint(
            "app_user_id IS NOT NULL OR (type = 'individual' AND payment_attempt_id IS NOT NULL)",
            name="ck_receipt_guest",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    receipt_number: Mapped[str] = mapped_column(String(32), unique=True)
    type: Mapped[ReceiptType] = mapped_column(pg_enum(ReceiptType))
    tax_year: Mapped[int] = mapped_column(
        SmallInteger, ForeignKey("app.receipt_counter.tax_year", ondelete="RESTRICT")
    )
    app_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    stripe_account_ref: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.stripe_account.id", ondelete="RESTRICT")
    )
    payment_attempt_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    stripe_invoice_id: Mapped[str | None] = mapped_column(String(255))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(CHAR(3))
    donation_count: Mapped[int] = mapped_column(SmallInteger, server_default=text("1"))
    donor_name: Mapped[str] = mapped_column(String(200))
    donor_address: Mapped[str] = mapped_column(String(500))
    status: Mapped[ReceiptStatus] = mapped_column(pg_enum(ReceiptStatus), server_default="issued")
    replaces_receipt_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.tax_receipt.id", ondelete="RESTRICT")
    )
    pdf_media_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.media_object.id", ondelete="RESTRICT")
    )
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TaxReceiptAggregateItem(Base):
    __tablename__ = "tax_receipt_aggregate_item"
    __table_args__ = (
        PrimaryKeyConstraint("aggregate_receipt_id", "receipt_id"),
        ForeignKeyConstraint(
            ["aggregate_receipt_id", "aggregate_type", "app_user_id", "tax_year"],
            [
                "app.tax_receipt.id",
                "app.tax_receipt.type",
                "app.tax_receipt.app_user_id",
                "app.tax_receipt.tax_year",
            ],
            name="fk_aggregate_item_aggregate",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["receipt_id", "item_type", "app_user_id", "tax_year"],
            [
                "app.tax_receipt.id",
                "app.tax_receipt.type",
                "app.tax_receipt.app_user_id",
                "app.tax_receipt.tax_year",
            ],
            name="fk_aggregate_item_receipt",
            ondelete="RESTRICT",
        ),
        Index("ix_aggregate_item_receipt", "receipt_id"),
        CheckConstraint(
            "aggregate_type = 'aggregate' AND item_type = 'individual'",
            name="ck_aggregate_item_types",
        ),
    )

    aggregate_receipt_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    receipt_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    app_user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    tax_year: Mapped[int] = mapped_column(SmallInteger)
    aggregate_type: Mapped[ReceiptType] = mapped_column(
        pg_enum(ReceiptType), server_default="aggregate"
    )
    item_type: Mapped[ReceiptType] = mapped_column(
        pg_enum(ReceiptType), server_default="individual"
    )


class ReceiptCounter(Base):
    __tablename__ = "receipt_counter"

    tax_year: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    last_number: Mapped[int] = mapped_column(Integer, server_default=text("0"))

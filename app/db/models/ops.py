"""API plumbing, files, notifications, audit and jobs (05 DBML, TableGroup ``ops``)."""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    PrimaryKeyConstraint,
    SmallInteger,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base, created_at, pg_enum, updated_at, uuid_pk
from app.domain.enums import (
    ActorType,
    IdempotencyState,
    MediaBucket,
    MediaPurpose,
    MediaStatus,
    NotificationStatus,
)


class IdempotencyKey(Base):
    __tablename__ = "idempotency_key"
    __table_args__ = (
        UniqueConstraint("app_user_id", "method", "route", "key", name="uq_idempotency_scope"),
        Index("ix_idempotency_expiry", "expires_at"),
        CheckConstraint(
            "(state = 'completed') = (response_status IS NOT NULL)", name="ck_idempotency_completed"
        ),
        CheckConstraint(
            "state = 'in_flight' OR in_flight_until IS NULL", name="ck_idempotency_lease"
        ),
        CheckConstraint(
            "response_status IS NULL OR response_status BETWEEN 200 AND 299",
            name="ck_idempotency_2xx",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    app_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    method: Mapped[str] = mapped_column(String(8))
    route: Mapped[str] = mapped_column(String(200))
    key: Mapped[uuid.UUID] = mapped_column(Uuid)
    request_hash: Mapped[bytes] = mapped_column(LargeBinary)
    state: Mapped[IdempotencyState] = mapped_column(
        pg_enum(IdempotencyState), server_default="in_flight"
    )
    in_flight_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    response_status: Mapped[int | None] = mapped_column(SmallInteger)
    response_body: Mapped[Any] = mapped_column(JSONB, nullable=True)  # any JSON body, or none
    created_at: Mapped[datetime] = created_at()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MediaObject(Base):
    __tablename__ = "media_object"
    __table_args__ = (
        Index("ix_media_status", "status", "created_at"),
        Index("ix_media_uploader", "uploaded_by"),
        CheckConstraint(
            "size_bytes IS NULL OR size_bytes BETWEEN 1 AND 26214400", name="ck_media_size"
        ),
        CheckConstraint(
            "purpose NOT IN ('aid_document','homework','tax_receipt_pdf','student_photo')"
            " OR bucket = 'private'",
            name="ck_media_private",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    purpose: Mapped[MediaPurpose] = mapped_column(pg_enum(MediaPurpose))
    bucket: Mapped[MediaBucket] = mapped_column(pg_enum(MediaBucket))
    s3_key: Mapped[str] = mapped_column(String(512), unique=True)
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[MediaStatus] = mapped_column(
        pg_enum(MediaStatus), server_default="pending_upload"
    )
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class Notification(Base):
    __tablename__ = "notification"
    __table_args__ = (
        Index(
            "ix_notification_status",
            "status",
            "created_at",
            postgresql_where=text("status = 'queued'"),
        ),
        Index("ix_notification_entity", "entity_type", "entity_id"),
        Index("ix_notification_recipient", "recipient_app_user_id"),
        Index("ix_notification_ses", "ses_message_id"),
        CheckConstraint("recipient_email = lower(recipient_email)", name="ck_notification_email"),
        CheckConstraint("locale IN ('en','ar')", name="ck_notification_locale"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    template: Mapped[str] = mapped_column(String(64))
    template_version: Mapped[int] = mapped_column(SmallInteger)
    locale: Mapped[str] = mapped_column(String(8), server_default="en")
    recipient_app_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    recipient_email: Mapped[str] = mapped_column(String(320))
    entity_type: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    dedupe_key: Mapped[str] = mapped_column(String(255), unique=True)
    status: Mapped[NotificationStatus] = mapped_column(
        pg_enum(NotificationStatus), server_default="queued"
    )
    attempts: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    ses_message_id: Mapped[str | None] = mapped_column(String(128))
    last_error: Mapped[str | None] = mapped_column(String(255))
    correlation_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created_at()
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = updated_at()


class NotificationRecipient(Base):
    __tablename__ = "notification_recipient"
    __table_args__ = (
        UniqueConstraint("topic", "email", name="uq_notification_recipient"),
        CheckConstraint(
            "topic IN ('application_submitted','tuition_payment_alerts','payment_alerts')",
            name="ck_notification_recipient_topic",
        ),
        CheckConstraint("email = lower(btrim(email))", name="ck_notification_recipient_email"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    topic: Mapped[str] = mapped_column(String(64))
    email: Mapped[str] = mapped_column(String(320))
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at()


class EmailSuppression(Base):
    __tablename__ = "email_suppression"
    __table_args__ = (
        CheckConstraint(
            "reason IN ('hard_bounce','complaint','soft_bounce')", name="ck_suppression_reason"
        ),
        CheckConstraint("email = lower(email)", name="ck_suppression_email"),
    )

    email: Mapped[str] = mapped_column(String(320), primary_key=True)
    reason: Mapped[str] = mapped_column(String(16))
    soft_bounce_count: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class AuditEvent(Base):
    __tablename__ = "audit_event"
    __table_args__ = (
        Index("ix_audit_time", "occurred_at"),
        Index("ix_audit_entity", "entity_type", "entity_id", "occurred_at"),
        Index("ix_audit_actor", "actor_app_user_id", "occurred_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    actor_type: Mapped[ActorType] = mapped_column(pg_enum(ActorType))
    actor_app_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    action: Mapped[str] = mapped_column(String(64))
    entity_type: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[str] = mapped_column(String(255))
    stripe_account_ref: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    changed_fields: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    correlation_id: Mapped[str | None] = mapped_column(String(64))


class OpsAlert(Base):
    __tablename__ = "ops_alert"
    __table_args__ = (
        Index("ix_ops_alert_time", "occurred_at"),
        Index("ix_ops_alert_latest", "source", "alarm_name", "occurred_at"),
        CheckConstraint("source IN ('cloudwatch','rds','budgets')", name="ck_ops_alert_source"),
        CheckConstraint("severity IN (1, 2)", name="ck_ops_alert_severity"),
        CheckConstraint("state IN ('alarm','ok','event')", name="ck_ops_alert_state"),
        CheckConstraint(
            "(source = 'cloudwatch') = (state <> 'event')", name="ck_ops_alert_state_source"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    sns_message_id: Mapped[str] = mapped_column(String(64), unique=True)
    source: Mapped[str] = mapped_column(String(16))
    alarm_name: Mapped[str] = mapped_column(String(255))
    severity: Mapped[int] = mapped_column(SmallInteger)
    state: Mapped[str] = mapped_column(String(8))
    reason: Mapped[str] = mapped_column(String(1024))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class JobRun(Base):
    __tablename__ = "job_run"
    __table_args__ = (
        PrimaryKeyConstraint("job", "run_date"),
        CheckConstraint("status IN ('running','succeeded','failed')", name="ck_job_run_status"),
    )

    job: Mapped[str] = mapped_column(String(64))
    run_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

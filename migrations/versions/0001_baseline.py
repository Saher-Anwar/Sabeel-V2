"""Fresh baseline of the 05 schema (05 §7): 60 tables, 48 enum types, grants and functions.

Built from the SQLAlchemy models, then completed by hand with what autogenerate cannot write: the
enum types (created once, shared by several tables), the FK cycle app_user <-> media_object, the
default privileges of the runtime roles, the ``touch_updated_at()`` trigger, the sequence
``membership_number_seq`` and the SECURITY DEFINER function ``purge_audit``. Runs as
``app_migrator`` with ``SET ROLE app_owner``, so ``app_owner`` owns every object.

The views ``operation`` and ``product_donation_stats`` come with the milestones that read them.

Revision ID: 0001
Revises:
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "app"
RUNTIME_ROLES = "app_api, app_worker, app_jobs"

ENUM_TYPES: dict[str, tuple[str, ...]] = {
    "app_user_status": ("active", "disabled", "anonymised"),
    "program_type": ("weekday", "weekend", "hafiz_boys", "hafiz_girls"),
    "weekend_day": ("saturday", "sunday"),
    "program_status": ("draft", "active", "archived"),
    "stripe_sync_status": ("pending", "synced", "failed"),
    "term_type": ("fall", "winter"),
    "student_gender": ("female", "male"),
    "application_type": ("new", "transition", "renewal"),
    "application_status": (
        "created",
        "submitted",
        "approved",
        "rejected",
        "withdrawn",
        "cancelled",
    ),
    "book_fee_exemption": ("none", "automatic", "manual"),
    "waitlist_status": ("waiting", "placed", "cancelled"),
    "enrollment_status": ("pending_confirmation", "active", "dropped", "completed"),
    "attendance_status": ("present", "absent", "excused", "late"),
    "aid_status": ("submitted", "approved", "denied"),
    "book_fee_status": (
        "pending",
        "payment_failed",
        "paid",
        "exempt",
        "partially_refunded",
        "refunded",
        "disputed_lost",
        "void",
    ),
    "request_status": ("pending", "approved", "denied"),
    "discount_type": ("financial_aid", "teacher", "sibling_tier"),
    "record_status": ("active", "archived"),
    "stripe_account_purpose": ("donations", "membership", "school"),
    "stripe_account_status": ("pending", "active", "deactivated"),
    "attempt_kind": (
        "donation",
        "donation_subscription",
        "membership_subscription",
        "scheduled_donation",
        "book_fee_offsession",
        "book_fee_checkout",
        "setup",
    ),
    "attempt_status": (
        "pending",
        "open",
        "requires_action",
        "processing",
        "succeeded",
        "failed",
        "canceled",
    ),
    "subscription_kind": ("tuition", "donation", "membership"),
    "subscription_status": (
        "scheduled",
        "creating",
        "incomplete",
        "incomplete_expired",
        "active",
        "past_due",
        "unpaid",
        "canceled",
    ),
    "refund_status": ("pending", "requires_action", "succeeded", "failed", "canceled"),
    "dispute_status": (
        "warning_needs_response",
        "warning_under_review",
        "warning_closed",
        "needs_response",
        "under_review",
        "won",
        "lost",
    ),
    "stripe_event_status": (
        "received",
        "processed",
        "ignored",
        "failed",
        "rejected_unknown_account",
        "rejected_pending",
        "rejected_deactivated",
        "rejected_mode",
        "rejected_bad_context",
    ),
    "outbox_status": ("pending", "sending", "done", "paused", "dead"),
    "product_type": ("donation", "membership", "partner"),
    "product_status": ("draft", "active", "archived"),
    "audience": ("public", "members", "hidden"),
    "price_mode": ("fixed", "flexible"),
    "billing_interval": ("one_time", "month", "year"),
    "membership_type": ("member", "associate"),
    "membership_application_status": (
        "submitted",
        "pending_payment",
        "active",
        "rejected",
        "withdrawn",
    ),
    "membership_status": ("active", "past_due", "ended"),
    "schedule_status": ("active", "cancelled", "completed"),
    "schedule_item_status": ("pending", "processing", "succeeded", "failed", "cancelled"),
    "receipt_type": ("individual", "aggregate"),
    "receipt_status": ("issued", "voided"),
    "poll_status": ("draft", "active", "closed"),
    "announcement_status": ("draft", "published", "archived"),
    "media_purpose": (
        "avatar",
        "student_photo",
        "banner",
        "logo",
        "reference_photo",
        "homework",
        "aid_document",
        "tax_receipt_pdf",
    ),
    "media_bucket": ("private", "public_media"),
    "media_status": ("pending_upload", "ready", "deleted"),
    "idempotency_state": ("in_flight", "completed"),
    "notification_status": (
        "queued",
        "sending",
        "sent",
        "failed",
        "suppressed",
        "bounced",
        "complained",
    ),
    "actor_type": ("user", "system", "stripe"),
}

TOUCHED_TABLES = (
    "app_user",
    "role",
    "parent",
    "student",
    "teacher",
    "program",
    "academic_term",
    "schedule",
    "classroom",
    "discount",
    "student_application",
    "waitlist_entry",
    "enrollment",
    "conducted_class",
    "attendance",
    "financial_aid_application",
    "book_fee",
    "stripe_account",
    "stripe_customer",
    "payment_attempt",
    "stripe_subscription",
    "refund",
    "dispute",
    "category",
    "partner",
    "product",
    "membership_application",
    "membership",
    "donation_schedule",
    "donation_schedule_item",
    "announcement",
    "reference_person",
    "poll",
    "ramadan_config",
    "media_object",
    "notification",
)

DEFAULT_PRIVILEGES = (
    # 05 §7: DML on every app table and sequence, never TRUNCATE or DDL. Functions are not
    # callable by PUBLIC unless granted (purge_audit is for app_jobs only).
    f"ALTER DEFAULT PRIVILEGES FOR ROLE app_owner IN SCHEMA {SCHEMA} "
    f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {RUNTIME_ROLES}",
    f"ALTER DEFAULT PRIVILEGES FOR ROLE app_owner IN SCHEMA {SCHEMA} "
    f"GRANT USAGE, SELECT ON SEQUENCES TO {RUNTIME_ROLES}",
    "ALTER DEFAULT PRIVILEGES FOR ROLE app_owner REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC",
)

TOUCH_UPDATED_AT = """
CREATE FUNCTION app.touch_updated_at() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END $$"""

PURGE_AUDIT = """
CREATE FUNCTION app.purge_audit(before timestamptz) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = app, pg_temp AS $$
DECLARE
    deleted bigint;
BEGIN
    IF before IS NULL OR before > now() - interval '7 years' THEN
        RAISE EXCEPTION 'purge_audit: cutoff % is not older than 7 years', before
            USING ERRCODE = '22023';
    END IF;
    DELETE FROM app.audit_event WHERE occurred_at < before;
    GET DIAGNOSTICS deleted = ROW_COUNT;
    RETURN deleted;
END $$"""


def enum(name: str) -> postgresql.ENUM:
    return postgresql.ENUM(name=name, schema=SCHEMA, create_type=False)


def upgrade() -> None:
    for statement in DEFAULT_PRIVILEGES:
        op.execute(statement)
    for name, values in ENUM_TYPES.items():
        labels = ", ".join(f"'{value}'" for value in values)
        op.execute(f"CREATE TYPE {SCHEMA}.{name} AS ENUM ({labels})")

    op.create_table(
        "app_user",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("cognito_sub", sa.Uuid(), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("phone_e164", sa.String(length=16), nullable=True),
        sa.Column("first_name", sa.String(length=100), nullable=True),
        sa.Column("last_name", sa.String(length=100), nullable=True),
        sa.Column("avatar_media_id", sa.Uuid(), nullable=True),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("gender", sa.String(length=32), nullable=True),
        sa.Column("occupation", sa.String(length=100), nullable=True),
        sa.Column("address_line1", sa.String(length=200), nullable=True),
        sa.Column("address_line2", sa.String(length=200), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("province", sa.CHAR(length=2), nullable=True),
        sa.Column("postal_code", sa.String(length=10), nullable=True),
        sa.Column("country", sa.CHAR(length=2), nullable=True),
        sa.Column("emergency_contact_name", sa.String(length=200), nullable=True),
        sa.Column("emergency_contact_phone", sa.String(length=16), nullable=True),
        sa.Column("email_locale", sa.String(length=8), server_default="en", nullable=False),
        sa.Column("status", enum("app_user_status"), server_default="active", nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("anonymised_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "(status = 'anonymised') = (anonymised_at IS NOT NULL)",
            name=op.f("ck_app_user_anonymised"),
        ),
        sa.CheckConstraint("email_locale IN ('en','ar')", name=op.f("ck_app_user_email_locale")),
        sa.CheckConstraint("phone_e164 ~ '^\\+[1-9][0-9]{6,14}$'", name=op.f("ck_app_user_phone")),
        sa.CheckConstraint(
            "status = 'anonymised' OR email IS NOT NULL", name=op.f("ck_app_user_email_required")
        ),
        sa.CheckConstraint("email = lower(btrim(email))", name=op.f("ck_app_user_email_lower")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_app_user")),
        sa.UniqueConstraint("cognito_sub", name=op.f("uq_app_user_cognito_sub")),
        sa.UniqueConstraint("email", name=op.f("uq_app_user_email")),
        schema="app",
    )
    op.create_index(
        "ix_app_user_created", "app_user", ["created_at", "id"], unique=False, schema="app"
    )
    op.create_index(
        "uq_app_user_phone",
        "app_user",
        ["phone_e164"],
        unique=True,
        schema="app",
        postgresql_where=sa.text("phone_e164 IS NOT NULL"),
    )
    op.create_table(
        "audit_event",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("actor_type", enum("actor_type"), nullable=False),
        sa.Column("actor_app_user_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("entity_id", sa.String(length=255), nullable=False),
        sa.Column("stripe_account_ref", sa.Uuid(), nullable=True),
        sa.Column("changed_fields", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("correlation_id", sa.String(length=64), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_event")),
        schema="app",
    )
    op.create_index(
        "ix_audit_actor",
        "audit_event",
        ["actor_app_user_id", "occurred_at"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_audit_entity",
        "audit_event",
        ["entity_type", "entity_id", "occurred_at"],
        unique=False,
        schema="app",
    )
    op.create_index("ix_audit_time", "audit_event", ["occurred_at"], unique=False, schema="app")
    op.create_table(
        "email_suppression",
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("reason", sa.String(length=16), nullable=False),
        sa.Column(
            "soft_bounce_count", sa.SmallInteger(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column(
            "first_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "reason IN ('hard_bounce','complaint','soft_bounce')",
            name=op.f("ck_suppression_reason"),
        ),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_suppression_email")),
        sa.PrimaryKeyConstraint("email", name=op.f("pk_email_suppression")),
        schema="app",
    )
    op.create_table(
        "job_run",
        sa.Column("job", sa.String(length=64), nullable=False),
        sa.Column("run_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("detail", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.CheckConstraint(
            "status IN ('running','succeeded','failed')", name=op.f("ck_job_run_status")
        ),
        sa.PrimaryKeyConstraint("job", "run_date", name=op.f("pk_job_run")),
        schema="app",
    )
    op.create_table(
        "ops_alert",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("sns_message_id", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("alarm_name", sa.String(length=255), nullable=False),
        sa.Column("severity", sa.SmallInteger(), nullable=False),
        sa.Column("state", sa.String(length=8), nullable=False),
        sa.Column("reason", sa.String(length=1024), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(source = 'cloudwatch') = (state <> 'event')", name=op.f("ck_ops_alert_state_source")
        ),
        sa.CheckConstraint(
            "source IN ('cloudwatch','rds','budgets')", name=op.f("ck_ops_alert_source")
        ),
        sa.CheckConstraint("state IN ('alarm','ok','event')", name=op.f("ck_ops_alert_state")),
        sa.CheckConstraint("severity IN (1, 2)", name=op.f("ck_ops_alert_severity")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ops_alert")),
        sa.UniqueConstraint("sns_message_id", name=op.f("uq_ops_alert_sns_message_id")),
        schema="app",
    )
    op.create_index(
        "ix_ops_alert_latest",
        "ops_alert",
        ["source", "alarm_name", "occurred_at"],
        unique=False,
        schema="app",
    )
    op.create_index("ix_ops_alert_time", "ops_alert", ["occurred_at"], unique=False, schema="app")
    op.create_table(
        "ramadan_config",
        sa.Column("hijri_year", sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint("end_date > start_date", name=op.f("ck_ramadan_dates")),
        sa.CheckConstraint("hijri_year BETWEEN 1400 AND 1600", name=op.f("ck_ramadan_year")),
        sa.PrimaryKeyConstraint("hijri_year", name=op.f("pk_ramadan_config")),
        schema="app",
    )
    op.create_table(
        "receipt_counter",
        sa.Column("tax_year", sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column("last_number", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.PrimaryKeyConstraint("tax_year", name=op.f("pk_receipt_counter")),
        schema="app",
    )
    op.create_table(
        "schedule",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("days_of_week", postgresql.ARRAY(sa.SmallInteger()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "cardinality(days_of_week) BETWEEN 1 AND 7 AND days_of_week <@"
            " ARRAY[1,2,3,4,5,6,7]::smallint[]",
            name=op.f("ck_schedule_days"),
        ),
        sa.CheckConstraint("end_time > start_time", name=op.f("ck_schedule_times")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_schedule")),
        schema="app",
    )
    op.create_table(
        "announcement",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("audience", enum("audience"), nullable=False),
        sa.Column("status", enum("announcement_status"), server_default="draft", nullable=False),
        sa.Column("publish_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "status <> 'published' OR publish_at IS NOT NULL",
            name=op.f("ck_announcement_publish_at"),
        ),
        sa.CheckConstraint(
            "expires_at IS NULL OR publish_at IS NULL OR expires_at > publish_at",
            name=op.f("ck_announcement_expiry"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["app.app_user.id"],
            name=op.f("fk_announcement_created_by"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_announcement")),
        schema="app",
    )
    op.create_index(
        "ix_announcement_visible",
        "announcement",
        ["status", "publish_at"],
        unique=False,
        schema="app",
    )
    op.create_table(
        "discount",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("type", enum("discount_type"), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("params", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("priority", sa.SmallInteger(), nullable=False),
        sa.Column("status", enum("record_status"), server_default="active", nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "jsonb_typeof(params) = 'object'", name=op.f("ck_discount_params_object")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["app.app_user.id"],
            name=op.f("fk_discount_created_by"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_discount")),
        sa.UniqueConstraint("name", name="uq_discount_name"),
        schema="app",
    )
    op.create_table(
        "idempotency_key",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("app_user_id", sa.Uuid(), nullable=False),
        sa.Column("method", sa.String(length=8), nullable=False),
        sa.Column("route", sa.String(length=200), nullable=False),
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("request_hash", sa.LargeBinary(), nullable=False),
        sa.Column("state", enum("idempotency_state"), server_default="in_flight", nullable=False),
        sa.Column("in_flight_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("response_status", sa.SmallInteger(), nullable=True),
        sa.Column("response_body", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(state = 'completed') = (response_status IS NOT NULL)",
            name=op.f("ck_idempotency_completed"),
        ),
        sa.CheckConstraint(
            "state = 'in_flight' OR in_flight_until IS NULL", name=op.f("ck_idempotency_lease")
        ),
        sa.CheckConstraint(
            "response_status IS NULL OR response_status BETWEEN 200 AND 299",
            name=op.f("ck_idempotency_2xx"),
        ),
        sa.ForeignKeyConstraint(
            ["app_user_id"],
            ["app.app_user.id"],
            name=op.f("fk_idempotency_key_app_user_id"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_idempotency_key")),
        sa.UniqueConstraint("app_user_id", "method", "route", "key", name="uq_idempotency_scope"),
        schema="app",
    )
    op.create_index(
        "ix_idempotency_expiry", "idempotency_key", ["expires_at"], unique=False, schema="app"
    )
    op.create_table(
        "media_object",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("purpose", enum("media_purpose"), nullable=False),
        sa.Column("bucket", enum("media_bucket"), nullable=False),
        sa.Column("s3_key", sa.String(length=512), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("status", enum("media_status"), server_default="pending_upload", nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "purpose NOT IN ('aid_document','homework','tax_receipt_pdf','student_photo')"
            " OR bucket = 'private'",
            name=op.f("ck_media_private"),
        ),
        sa.CheckConstraint(
            "size_bytes IS NULL OR size_bytes BETWEEN 1 AND 26214400", name=op.f("ck_media_size")
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"],
            ["app.app_user.id"],
            name=op.f("fk_media_object_uploaded_by"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_media_object")),
        sa.UniqueConstraint("s3_key", name=op.f("uq_media_object_s3_key")),
        schema="app",
    )
    op.create_index(
        "ix_media_status", "media_object", ["status", "created_at"], unique=False, schema="app"
    )
    op.create_index(
        "ix_media_uploader", "media_object", ["uploaded_by"], unique=False, schema="app"
    )
    # app_user and media_object reference each other: this FK follows both tables.
    op.create_foreign_key(
        op.f("fk_app_user_avatar_media_id"),
        "app_user",
        "media_object",
        ["avatar_media_id"],
        ["id"],
        source_schema=SCHEMA,
        referent_schema=SCHEMA,
        ondelete="SET NULL",
    )
    op.create_table(
        "membership_application",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("app_user_id", sa.Uuid(), nullable=False),
        sa.Column("membership_type", enum("membership_type"), nullable=False),
        sa.Column(
            "status",
            enum("membership_application_status"),
            server_default="submitted",
            nullable=False,
        ),
        sa.Column(
            "reference_answers",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "dependant_answers",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("decision_reason", sa.String(length=1000), nullable=True),
        sa.Column(
            "submitted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "jsonb_typeof(reference_answers) = 'array' AND jsonb_typeof(dependant_answers)"
            " = 'array'",
            name=op.f("ck_membership_application_json"),
        ),
        sa.ForeignKeyConstraint(
            ["app_user_id"],
            ["app.app_user.id"],
            name=op.f("fk_membership_application_app_user_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["decided_by"],
            ["app.app_user.id"],
            name=op.f("fk_membership_application_decided_by"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_membership_application")),
        schema="app",
    )
    op.create_index(
        "ix_membership_application_status",
        "membership_application",
        ["status", "submitted_at"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_membership_application_user",
        "membership_application",
        ["app_user_id", "submitted_at"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "uq_membership_application_open",
        "membership_application",
        ["app_user_id"],
        unique=True,
        schema="app",
        postgresql_where=sa.text("status IN ('submitted', 'pending_payment')"),
    )
    op.create_table(
        "notification",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("template", sa.String(length=64), nullable=False),
        sa.Column("template_version", sa.SmallInteger(), nullable=False),
        sa.Column("locale", sa.String(length=8), server_default="en", nullable=False),
        sa.Column("recipient_app_user_id", sa.Uuid(), nullable=True),
        sa.Column("recipient_email", sa.String(length=320), nullable=False),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("dedupe_key", sa.String(length=255), nullable=False),
        sa.Column("status", enum("notification_status"), server_default="queued", nullable=False),
        sa.Column("attempts", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("ses_message_id", sa.String(length=128), nullable=True),
        sa.Column("last_error", sa.String(length=255), nullable=True),
        sa.Column("correlation_id", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("locale IN ('en','ar')", name=op.f("ck_notification_locale")),
        sa.CheckConstraint(
            "recipient_email = lower(recipient_email)", name=op.f("ck_notification_email")
        ),
        sa.ForeignKeyConstraint(
            ["recipient_app_user_id"],
            ["app.app_user.id"],
            name=op.f("fk_notification_recipient_app_user_id"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notification")),
        sa.UniqueConstraint("dedupe_key", name=op.f("uq_notification_dedupe_key")),
        schema="app",
    )
    op.create_index(
        "ix_notification_entity",
        "notification",
        ["entity_type", "entity_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_notification_recipient",
        "notification",
        ["recipient_app_user_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_notification_ses", "notification", ["ses_message_id"], unique=False, schema="app"
    )
    op.create_index(
        "ix_notification_status",
        "notification",
        ["status", "created_at"],
        unique=False,
        schema="app",
        postgresql_where=sa.text("status = 'queued'"),
    )
    op.create_table(
        "notification_recipient",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("topic", sa.String(length=64), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "topic IN ('application_submitted','tuition_payment_alerts','payment_alerts')",
            name=op.f("ck_notification_recipient_topic"),
        ),
        sa.CheckConstraint(
            "email = lower(btrim(email))", name=op.f("ck_notification_recipient_email")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["app.app_user.id"],
            name=op.f("fk_notification_recipient_created_by"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notification_recipient")),
        sa.UniqueConstraint("topic", "email", name="uq_notification_recipient"),
        schema="app",
    )
    op.create_table(
        "parent",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("app_user_id", sa.Uuid(), nullable=False),
        sa.Column("spouse_parent_id", sa.Uuid(), nullable=True),
        sa.Column("spouse_name", sa.String(length=200), nullable=True),
        sa.Column("spouse_email", sa.String(length=320), nullable=True),
        sa.Column("spouse_phone_e164", sa.String(length=16), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "spouse_parent_id IS DISTINCT FROM id", name=op.f("ck_parent_not_own_spouse")
        ),
        sa.ForeignKeyConstraint(
            ["app_user_id"],
            ["app.app_user.id"],
            name=op.f("fk_parent_app_user_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["spouse_parent_id"],
            ["app.parent.id"],
            name=op.f("fk_parent_spouse_parent_id"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_parent")),
        sa.UniqueConstraint("app_user_id", name=op.f("uq_parent_app_user_id")),
        schema="app",
    )
    op.create_index("ix_parent_spouse", "parent", ["spouse_parent_id"], unique=False, schema="app")
    op.create_table(
        "poll",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("audience", enum("audience"), nullable=False),
        sa.Column("status", enum("poll_status"), server_default="draft", nullable=False),
        sa.Column("opens_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closes_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "anonymous_voting", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "closes_at IS NULL OR opens_at IS NULL OR closes_at > opens_at",
            name=op.f("ck_poll_window"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["app.app_user.id"],
            name=op.f("fk_poll_created_by"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_poll")),
        schema="app",
    )
    op.create_index(
        "ix_poll_due_close", "poll", ["status", "closes_at"], unique=False, schema="app"
    )
    op.create_index("ix_poll_due_open", "poll", ["status", "opens_at"], unique=False, schema="app")
    op.create_index(
        "ix_poll_list", "poll", ["status", "audience", "created_at"], unique=False, schema="app"
    )
    op.create_table(
        "role",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("is_system", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["app.app_user.id"],
            name=op.f("fk_role_created_by"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_role")),
        schema="app",
    )
    op.create_index(
        "uq_role_name", "role", [sa.literal_column("lower(name)")], unique=True, schema="app"
    )
    op.create_table(
        "stripe_account",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("stripe_account_id", sa.String(length=255), nullable=False),
        sa.Column("livemode", sa.Boolean(), nullable=False),
        sa.Column("purpose", enum("stripe_account_purpose"), nullable=False),
        sa.Column("publishable_key", sa.String(length=255), nullable=False),
        sa.Column(
            "status", enum("stripe_account_status"), server_default="pending", nullable=False
        ),
        sa.Column("status_reason", sa.String(length=64), nullable=True),
        sa.Column(
            "consecutive_health_failures",
            sa.SmallInteger(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pk_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "publishable_key ~ CASE WHEN livemode THEN '^pk_live_[A-Za-z0-9]+$' ELSE"
            " '^pk_test_[A-Za-z0-9]+$' END",
            name=op.f("ck_stripe_account_pk_mode"),
        ),
        sa.CheckConstraint(
            "status <> 'active' OR (verified_at IS NOT NULL AND pk_verified_at IS NOT NULL)",
            name=op.f("ck_stripe_account_active_verified"),
        ),
        sa.CheckConstraint(
            "stripe_account_id ~ '^acct_[A-Za-z0-9]+$'", name=op.f("ck_stripe_account_id")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["app.app_user.id"],
            name=op.f("fk_stripe_account_created_by"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["app.app_user.id"],
            name=op.f("fk_stripe_account_updated_by"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stripe_account")),
        sa.UniqueConstraint("stripe_account_id", "livemode", name="uq_stripe_account_acct"),
        schema="app",
    )
    op.create_index(
        "uq_stripe_account_active_purpose",
        "stripe_account",
        ["purpose"],
        unique=True,
        schema="app",
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_table(
        "stripe_account_ignored",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("stripe_account_id", sa.String(length=255), nullable=False),
        sa.Column("livemode", sa.Boolean(), nullable=False),
        sa.Column("label", sa.String(length=100), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "stripe_account_id ~ '^acct_[A-Za-z0-9]+$'", name=op.f("ck_stripe_account_ignored_id")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["app.app_user.id"],
            name=op.f("fk_stripe_account_ignored_created_by"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stripe_account_ignored")),
        sa.UniqueConstraint("stripe_account_id", "livemode", name="uq_stripe_account_ignored_acct"),
        schema="app",
    )
    op.create_table(
        "teacher",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("app_user_id", sa.Uuid(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("joined_on", sa.Date(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["app_user_id"],
            ["app.app_user.id"],
            name=op.f("fk_teacher_app_user_id"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_teacher")),
        sa.UniqueConstraint("app_user_id", name="uq_teacher_user"),
        schema="app",
    )
    op.create_table(
        "category",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("banner_media_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(
            ["banner_media_id"],
            ["app.media_object.id"],
            name=op.f("fk_category_banner_media_id"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_category")),
        schema="app",
    )
    op.create_index(
        "uq_category_name",
        "category",
        [sa.literal_column("lower(name)")],
        unique=True,
        schema="app",
    )
    op.create_table(
        "financial_aid_application",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=False),
        sa.Column("start_year", sa.SmallInteger(), nullable=False),
        sa.Column("status", enum("aid_status"), server_default="submitted", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("discount_percent_granted", sa.SmallInteger(), nullable=True),
        sa.Column("decision_reason", sa.String(length=500), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "(status = 'approved') = (discount_percent_granted IS NOT NULL)",
            name=op.f("ck_aid_approved_percent"),
        ),
        sa.CheckConstraint(
            "(status = 'submitted') = (decided_at IS NULL)", name=op.f("ck_aid_decided")
        ),
        sa.CheckConstraint(
            "discount_percent_granted IS NULL OR discount_percent_granted BETWEEN 0 AND 100",
            name=op.f("ck_aid_percent"),
        ),
        sa.ForeignKeyConstraint(
            ["decided_by"],
            ["app.app_user.id"],
            name=op.f("fk_financial_aid_application_decided_by"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["app.parent.id"],
            name=op.f("fk_financial_aid_application_parent_id"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_financial_aid_application")),
        sa.UniqueConstraint("id", "parent_id", "start_year", name="uq_aid_id_parent_year"),
        schema="app",
    )
    op.create_index(
        "ix_aid_parent",
        "financial_aid_application",
        ["parent_id", "created_at"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_aid_status",
        "financial_aid_application",
        ["status", "created_at"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "uq_aid_parent_year",
        "financial_aid_application",
        ["parent_id", "start_year"],
        unique=True,
        schema="app",
        postgresql_where=sa.text("status IN ('submitted', 'approved')"),
    )
    op.create_table(
        "partner",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("website_url", sa.String(length=500), nullable=True),
        sa.Column("logo_media_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(
            ["logo_media_id"],
            ["app.media_object.id"],
            name=op.f("fk_partner_logo_media_id"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_partner")),
        schema="app",
    )
    op.create_table(
        "poll_option",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("poll_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("label", sa.String(length=200), nullable=False),
        sa.ForeignKeyConstraint(
            ["poll_id"], ["app.poll.id"], name=op.f("fk_poll_option_poll_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_poll_option")),
        sa.UniqueConstraint("id", "poll_id", name="uq_poll_option_id_poll"),
        sa.UniqueConstraint("poll_id", "position", name="uq_poll_option_position"),
        schema="app",
    )
    op.create_table(
        "program",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("type", enum("program_type"), nullable=False),
        sa.Column("weekend_day", enum("weekend_day"), nullable=True),
        sa.Column("start_year", sa.SmallInteger(), nullable=False),
        sa.Column("end_year", sa.SmallInteger(), nullable=False),
        sa.Column("max_classes", sa.SmallInteger(), nullable=False),
        sa.Column("price_minor", sa.BigInteger(), nullable=False),
        sa.Column("book_fee_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.CHAR(length=3), nullable=False),
        sa.Column("status", enum("program_status"), server_default="draft", nullable=False),
        sa.Column("stripe_account_ref", sa.Uuid(), nullable=True),
        sa.Column("stripe_product_id", sa.String(length=255), nullable=True),
        sa.Column("stripe_price_id", sa.String(length=255), nullable=True),
        sa.Column(
            "stripe_sync_status",
            enum("stripe_sync_status"),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "(type = 'weekend') = (weekend_day IS NOT NULL)", name=op.f("ck_program_weekend_day")
        ),
        sa.CheckConstraint("currency = 'cad'", name=op.f("ck_program_currency")),
        sa.CheckConstraint(
            "status <> 'active' OR stripe_price_id IS NOT NULL",
            name=op.f("ck_program_active_priced"),
        ),
        sa.CheckConstraint("end_year >= start_year", name=op.f("ck_program_years")),
        sa.CheckConstraint("max_classes > 0", name=op.f("ck_program_max_classes")),
        sa.CheckConstraint(
            "price_minor >= 0 AND book_fee_minor >= 0", name=op.f("ck_program_amounts")
        ),
        sa.ForeignKeyConstraint(
            ["stripe_account_ref"],
            ["app.stripe_account.id"],
            name="fk_program_stripe_account",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_program")),
        sa.UniqueConstraint("id", "start_year", name="uq_program_id_year"),
        sa.UniqueConstraint(
            "type",
            "weekend_day",
            "start_year",
            name="uq_program_offering",
            postgresql_nulls_not_distinct=True,
        ),
        schema="app",
    )
    op.create_index(
        "ix_program_status", "program", ["status", "created_at"], unique=False, schema="app"
    )
    op.create_index(
        "ix_program_stripe_account", "program", ["stripe_account_ref"], unique=False, schema="app"
    )
    op.create_table(
        "reconciliation_finding",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("run_date", sa.Date(), nullable=False),
        sa.Column("stripe_account_ref", sa.Uuid(), nullable=False),
        sa.Column("check_code", sa.String(length=8), nullable=False),
        sa.Column("object_type", sa.String(length=32), nullable=True),
        sa.Column("stripe_object_id", sa.String(length=255), nullable=True),
        sa.Column("local_ref", sa.String(length=64), nullable=True),
        sa.Column("action", sa.String(length=16), nullable=False),
        sa.Column("detail", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint("action IN ('auto_fixed','alerted')", name=op.f("ck_finding_action")),
        sa.ForeignKeyConstraint(
            ["resolved_by"],
            ["app.app_user.id"],
            name=op.f("fk_reconciliation_finding_resolved_by"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["stripe_account_ref"],
            ["app.stripe_account.id"],
            name=op.f("fk_reconciliation_finding_stripe_account_ref"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reconciliation_finding")),
        schema="app",
    )
    op.create_index(
        "ix_finding_account_run",
        "reconciliation_finding",
        ["stripe_account_ref", "run_date"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_finding_open",
        "reconciliation_finding",
        ["resolved_at"],
        unique=False,
        schema="app",
        postgresql_where=sa.text("resolved_at IS NULL"),
    )
    op.create_table(
        "reference_person",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("first_name", sa.String(length=100), nullable=False),
        sa.Column("last_name", sa.String(length=100), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=True),
        sa.Column("photo_media_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(
            ["photo_media_id"],
            ["app.media_object.id"],
            name=op.f("fk_reference_person_photo_media_id"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reference_person")),
        schema="app",
    )
    op.create_table(
        "role_assignment",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("app_user_id", sa.Uuid(), nullable=False),
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("granted_by", sa.Uuid(), nullable=True),
        sa.Column(
            "granted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["app_user_id"],
            ["app.app_user.id"],
            name=op.f("fk_role_assignment_app_user_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["granted_by"],
            ["app.app_user.id"],
            name=op.f("fk_role_assignment_granted_by"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["app.role.id"],
            name=op.f("fk_role_assignment_role_id"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_role_assignment")),
        sa.UniqueConstraint("app_user_id", "role_id", name="uq_role_assignment"),
        schema="app",
    )
    op.create_index(
        "ix_role_assignment_role", "role_assignment", ["role_id"], unique=False, schema="app"
    )
    op.create_table(
        "role_permission",
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("permission", sa.String(length=64), nullable=False),
        sa.CheckConstraint(
            "permission ~ '^[a-z_]+(\\.[a-z_]+)?$'", name=op.f("ck_role_permission_format")
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["app.role.id"],
            name=op.f("fk_role_permission_role_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("role_id", "permission", name=op.f("pk_role_permission")),
        schema="app",
    )
    op.create_index(
        "ix_role_permission_permission",
        "role_permission",
        ["permission"],
        unique=False,
        schema="app",
    )
    op.create_table(
        "role_program_scope",
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("program_type", enum("program_type"), nullable=False),
        sa.ForeignKeyConstraint(
            ["role_id"], ["app.role.id"], name="fk_role_program_scope_role", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("role_id", "program_type", name=op.f("pk_role_program_scope")),
        schema="app",
    )
    op.create_table(
        "stripe_customer",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("stripe_account_ref", sa.Uuid(), nullable=False),
        sa.Column("app_user_id", sa.Uuid(), nullable=True),
        sa.Column("stripe_customer_id", sa.String(length=255), nullable=True),
        sa.Column("origin", sa.String(length=16), nullable=False),
        sa.Column("idempotency_key", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "origin = 'external' OR app_user_id IS NOT NULL", name=op.f("ck_stripe_customer_user")
        ),
        sa.CheckConstraint("origin IN ('app','external')", name=op.f("ck_stripe_customer_origin")),
        sa.ForeignKeyConstraint(
            ["app_user_id"],
            ["app.app_user.id"],
            name=op.f("fk_stripe_customer_app_user_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["stripe_account_ref"],
            ["app.stripe_account.id"],
            name=op.f("fk_stripe_customer_stripe_account_ref"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stripe_customer")),
        sa.UniqueConstraint("id", "stripe_account_ref", name="uq_stripe_customer_id_account"),
        sa.UniqueConstraint("idempotency_key", name=op.f("uq_stripe_customer_idempotency_key")),
        sa.UniqueConstraint("stripe_account_ref", "app_user_id", name="uq_stripe_customer_user"),
        sa.UniqueConstraint(
            "stripe_account_ref", "stripe_customer_id", name="uq_stripe_customer_id"
        ),
        schema="app",
    )
    op.create_index(
        "ix_stripe_customer_account",
        "stripe_customer",
        ["stripe_account_ref"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_stripe_customer_app_user",
        "stripe_customer",
        ["app_user_id"],
        unique=False,
        schema="app",
    )
    op.create_table(
        "stripe_event",
        sa.Column("id", sa.String(length=255), nullable=False),
        sa.Column("stripe_account_ref", sa.Uuid(), nullable=True),
        sa.Column("context", sa.String(length=255), nullable=True),
        sa.Column("livemode", sa.Boolean(), nullable=False),
        sa.Column("type", sa.String(length=255), nullable=False),
        sa.Column("related_object_type", sa.String(length=255), nullable=True),
        sa.Column("related_object_id", sa.String(length=255), nullable=True),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("status", enum("stripe_event_status"), server_default="received", nullable=False),
        sa.Column("attempts", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("last_error", sa.String(length=255), nullable=True),
        sa.Column("notification", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("correlation_id", sa.String(length=64), nullable=True),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "source IN ('webhook','reconcile','replay')", name=op.f("ck_stripe_event_source")
        ),
        sa.CheckConstraint(
            "status::text LIKE 'rejected_%' OR stripe_account_ref IS NOT NULL",
            name=op.f("ck_stripe_event_account"),
        ),
        sa.ForeignKeyConstraint(
            ["stripe_account_ref"],
            ["app.stripe_account.id"],
            name=op.f("fk_stripe_event_stripe_account_ref"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stripe_event")),
        schema="app",
    )
    op.create_index(
        "ix_stripe_event_object",
        "stripe_event",
        ["stripe_account_ref", "related_object_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_stripe_event_status",
        "stripe_event",
        ["status", "received_at"],
        unique=False,
        schema="app",
    )
    op.create_table(
        "student",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("first_name", sa.String(length=100), nullable=False),
        sa.Column("last_name", sa.String(length=100), nullable=False),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("gender", enum("student_gender"), nullable=True),
        sa.Column("medical_notes", sa.Text(), nullable=True),
        sa.Column("special_care_options", sa.Text(), nullable=True),
        sa.Column("preferred_language", sa.String(length=35), nullable=True),
        sa.Column("photo_media_id", sa.Uuid(), nullable=True),
        sa.Column("medical_consent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("medical_consent_version", sa.String(length=16), nullable=True),
        sa.Column("photo_consent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("photo_consent_version", sa.String(length=16), nullable=True),
        sa.Column("memorized_3_juz", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("anonymised_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "(medical_consent_at IS NULL) = (medical_consent_version IS NULL)",
            name=op.f("ck_student_medical_consent_pair"),
        ),
        sa.CheckConstraint(
            "(photo_consent_at IS NULL) = (photo_consent_version IS NULL)",
            name=op.f("ck_student_photo_consent_pair"),
        ),
        sa.CheckConstraint(
            "anonymised_at IS NULL OR (date_of_birth IS NULL AND medical_notes IS NULL AND"
            " special_care_options IS NULL AND photo_media_id IS NULL)",
            name=op.f("ck_student_anonymised"),
        ),
        sa.CheckConstraint(
            "medical_notes IS NULL OR medical_consent_at IS NOT NULL",
            name=op.f("ck_student_medical_consent"),
        ),
        sa.CheckConstraint(
            "photo_media_id IS NULL OR photo_consent_at IS NOT NULL",
            name=op.f("ck_student_photo_consent"),
        ),
        sa.ForeignKeyConstraint(
            ["photo_media_id"],
            ["app.media_object.id"],
            name=op.f("fk_student_photo_media_id"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_student")),
        schema="app",
    )
    op.create_table(
        "academic_term",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("program_id", sa.Uuid(), nullable=False),
        sa.Column("term_type", enum("term_type"), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint("end_date > start_date", name=op.f("ck_term_dates")),
        sa.ForeignKeyConstraint(
            ["program_id"], ["app.program.id"], name="fk_term_program", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_academic_term")),
        sa.UniqueConstraint("program_id", "term_type", name="uq_term_program_type"),
        schema="app",
    )
    op.create_table(
        "classroom",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("program_id", sa.Uuid(), nullable=False),
        sa.Column("schedule_id", sa.Uuid(), nullable=False),
        sa.Column("teacher_id", sa.Uuid(), nullable=True),
        sa.Column("substitute_teacher_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("capacity", sa.SmallInteger(), nullable=False),
        sa.Column("min_age", sa.SmallInteger(), nullable=True),
        sa.Column("max_age", sa.SmallInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint("capacity > 0", name=op.f("ck_classroom_capacity")),
        sa.CheckConstraint(
            "min_age IS NULL OR max_age IS NULL OR min_age <= max_age",
            name=op.f("ck_classroom_ages"),
        ),
        sa.CheckConstraint(
            "substitute_teacher_id IS DISTINCT FROM teacher_id",
            name=op.f("ck_classroom_substitute"),
        ),
        sa.ForeignKeyConstraint(
            ["program_id"], ["app.program.id"], name="fk_classroom_program", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["schedule_id"], ["app.schedule.id"], name="fk_classroom_schedule", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["substitute_teacher_id"],
            ["app.teacher.id"],
            name="fk_classroom_substitute",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["teacher_id"], ["app.teacher.id"], name="fk_classroom_teacher", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_classroom")),
        sa.UniqueConstraint("id", "program_id", name="uq_classroom_id_program"),
        sa.UniqueConstraint("program_id", "name", name="uq_classroom_name"),
        schema="app",
    )
    op.create_index(
        "ix_classroom_schedule", "classroom", ["schedule_id"], unique=False, schema="app"
    )
    op.create_index(
        "ix_classroom_substitute",
        "classroom",
        ["substitute_teacher_id"],
        unique=False,
        schema="app",
    )
    op.create_index("ix_classroom_teacher", "classroom", ["teacher_id"], unique=False, schema="app")
    op.create_table(
        "donation_schedule",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("app_user_id", sa.Uuid(), nullable=False),
        sa.Column("stripe_account_ref", sa.Uuid(), nullable=False),
        sa.Column("stripe_customer_ref", sa.Uuid(), nullable=False),
        sa.Column("stripe_payment_method_id", sa.String(length=255), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.CHAR(length=3), nullable=False),
        sa.Column("status", enum("schedule_status"), server_default="active", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "amount_minor > 0 AND currency = 'cad'", name=op.f("ck_donation_schedule_amount")
        ),
        sa.ForeignKeyConstraint(
            ["app_user_id"],
            ["app.app_user.id"],
            name=op.f("fk_donation_schedule_app_user_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["stripe_account_ref"],
            ["app.stripe_account.id"],
            name=op.f("fk_donation_schedule_stripe_account_ref"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["stripe_customer_ref", "stripe_account_ref"],
            ["app.stripe_customer.id", "app.stripe_customer.stripe_account_ref"],
            name="fk_donation_schedule_customer",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_donation_schedule")),
        schema="app",
    )
    op.create_index(
        "ix_donation_schedule_account",
        "donation_schedule",
        ["stripe_account_ref"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_donation_schedule_customer",
        "donation_schedule",
        ["stripe_customer_ref"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_donation_schedule_user",
        "donation_schedule",
        ["app_user_id", "created_at"],
        unique=False,
        schema="app",
    )
    op.create_table(
        "financial_aid_document",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("financial_aid_application_id", sa.Uuid(), nullable=False),
        sa.Column("media_object_id", sa.Uuid(), nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["financial_aid_application_id"],
            ["app.financial_aid_application.id"],
            name="fk_aid_document_application",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["media_object_id"],
            ["app.media_object.id"],
            name=op.f("fk_financial_aid_document_media_object_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"],
            ["app.app_user.id"],
            name=op.f("fk_financial_aid_document_uploaded_by"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_financial_aid_document")),
        sa.UniqueConstraint(
            "media_object_id", name=op.f("uq_financial_aid_document_media_object_id")
        ),
        schema="app",
    )
    op.create_index(
        "ix_aid_document_application",
        "financial_aid_document",
        ["financial_aid_application_id"],
        unique=False,
        schema="app",
    )
    op.create_table(
        "outbox",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("stripe_account_ref", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("op", sa.String(length=32), nullable=False),
        sa.Column("dedupe_key", sa.String(length=255), nullable=False),
        sa.Column("group_key", sa.String(length=128), nullable=False),
        sa.Column("aggregate_type", sa.String(length=32), nullable=False),
        sa.Column("aggregate_id", sa.Uuid(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("idempotency_key", sa.String(length=255), nullable=True),
        sa.Column("key_generation", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("status", enum("outbox_status"), server_default="pending", nullable=False),
        sa.Column("attempts", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(length=255), nullable=True),
        sa.Column("problem", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("result_stripe_id", sa.String(length=255), nullable=True),
        sa.Column("source_event_id", sa.String(length=255), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("correlation_id", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("enqueued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(kind = 'stripe_call') = (idempotency_key IS NOT NULL AND stripe_account_ref"
            " IS NOT NULL)",
            name=op.f("ck_outbox_stripe_call"),
        ),
        sa.CheckConstraint(
            "(status = 'done') = (done_at IS NOT NULL)", name=op.f("ck_outbox_done")
        ),
        sa.CheckConstraint("kind IN ('stripe_call','domain')", name=op.f("ck_outbox_kind")),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["app.app_user.id"],
            name=op.f("fk_outbox_created_by"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_event_id"],
            ["app.stripe_event.id"],
            name=op.f("fk_outbox_source_event_id"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["stripe_account_ref"],
            ["app.stripe_account.id"],
            name=op.f("fk_outbox_stripe_account_ref"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outbox")),
        sa.UniqueConstraint("dedupe_key", name=op.f("uq_outbox_dedupe_key")),
        sa.UniqueConstraint("idempotency_key", name=op.f("uq_outbox_idempotency_key")),
        schema="app",
    )
    op.create_index(
        "ix_outbox_account", "outbox", ["stripe_account_ref"], unique=False, schema="app"
    )
    op.create_index(
        "ix_outbox_account_status",
        "outbox",
        ["stripe_account_ref", "status"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_outbox_aggregate",
        "outbox",
        ["aggregate_type", "aggregate_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_outbox_creator", "outbox", ["created_by", "created_at"], unique=False, schema="app"
    )
    op.create_index(
        "ix_outbox_due",
        "outbox",
        ["status", "next_attempt_at"],
        unique=False,
        schema="app",
        postgresql_where=sa.text("status IN ('pending', 'sending')"),
    )
    op.create_index(
        "ix_outbox_source_event", "outbox", ["source_event_id"], unique=False, schema="app"
    )
    op.create_table(
        "poll_vote",
        sa.Column("poll_id", sa.Uuid(), nullable=False),
        sa.Column("app_user_id", sa.Uuid(), nullable=False),
        sa.Column("poll_option_id", sa.Uuid(), nullable=False),
        sa.Column(
            "voted_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["app_user_id"],
            ["app.app_user.id"],
            name=op.f("fk_poll_vote_app_user_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["poll_id"], ["app.poll.id"], name=op.f("fk_poll_vote_poll_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["poll_option_id", "poll_id"],
            ["app.poll_option.id", "app.poll_option.poll_id"],
            name="fk_poll_vote_option",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("poll_id", "app_user_id", name=op.f("pk_poll_vote")),
        schema="app",
    )
    op.create_index(
        "ix_poll_vote_option",
        "poll_vote",
        ["poll_option_id", "poll_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_poll_vote_user", "poll_vote", ["app_user_id", "voted_at"], unique=False, schema="app"
    )
    op.create_table(
        "product",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("type", enum("product_type"), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.String(length=1000), nullable=True),
        sa.Column("long_description", sa.Text(), nullable=True),
        sa.Column("banner_media_id", sa.Uuid(), nullable=True),
        sa.Column("category_id", sa.Uuid(), nullable=True),
        sa.Column("featured", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("visibility", enum("audience"), server_default="public", nullable=False),
        sa.Column("status", enum("product_status"), server_default="draft", nullable=False),
        sa.Column("stripe_account_ref", sa.Uuid(), nullable=True),
        sa.Column("stripe_product_id", sa.String(length=255), nullable=True),
        sa.Column("stripe_price_id", sa.String(length=255), nullable=True),
        sa.Column("price_mode", enum("price_mode"), nullable=False),
        sa.Column("price_minor", sa.BigInteger(), nullable=True),
        sa.Column("min_amount_minor", sa.BigInteger(), nullable=True),
        sa.Column("max_amount_minor", sa.BigInteger(), nullable=True),
        sa.Column("currency", sa.CHAR(length=3), nullable=True),
        sa.Column(
            "billing_interval", enum("billing_interval"), server_default="one_time", nullable=False
        ),
        sa.Column("goal_minor", sa.BigInteger(), nullable=True),
        sa.Column("close_on_goal", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "stripe_sync_status",
            enum("stripe_sync_status"),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "(type = 'partner') = (stripe_account_ref IS NULL)",
            name=op.f("ck_product_stripe_account"),
        ),
        sa.CheckConstraint(
            "price_mode <> 'fixed' OR type = 'partner' OR price_minor > 0",
            name=op.f("ck_product_fixed_price"),
        ),
        sa.CheckConstraint(
            "price_mode <> 'flexible' OR (min_amount_minor > 0 AND max_amount_minor >="
            " min_amount_minor)",
            name=op.f("ck_product_flexible_bounds"),
        ),
        sa.CheckConstraint(
            "type <> 'membership' OR (price_mode = 'fixed' AND billing_interval <> 'one_time')",
            name=op.f("ck_product_membership"),
        ),
        sa.CheckConstraint(
            "type = 'partner' OR currency = 'cad'", name=op.f("ck_product_currency")
        ),
        sa.CheckConstraint("goal_minor IS NULL OR goal_minor > 0", name=op.f("ck_product_goal")),
        sa.ForeignKeyConstraint(
            ["banner_media_id"],
            ["app.media_object.id"],
            name=op.f("fk_product_banner_media_id"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["app.category.id"],
            name=op.f("fk_product_category_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["app.app_user.id"],
            name=op.f("fk_product_created_by"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["stripe_account_ref"],
            ["app.stripe_account.id"],
            name=op.f("fk_product_stripe_account_ref"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product")),
        sa.UniqueConstraint("id", "stripe_account_ref", name="uq_product_id_account"),
        sa.UniqueConstraint("stripe_account_ref", "stripe_product_id", name="uq_product_stripe_id"),
        schema="app",
    )
    op.create_index("ix_product_category", "product", ["category_id"], unique=False, schema="app")
    op.create_index(
        "ix_product_list", "product", ["status", "type", "created_at"], unique=False, schema="app"
    )
    op.create_index(
        "uq_product_active_membership",
        "product",
        ["type"],
        unique=True,
        schema="app",
        postgresql_where=sa.text("type = 'membership' AND status = 'active'"),
    )
    op.create_table(
        "program_discount",
        sa.Column("program_id", sa.Uuid(), nullable=False),
        sa.Column("discount_id", sa.Uuid(), nullable=False),
        sa.Column("attached_by", sa.Uuid(), nullable=True),
        sa.Column(
            "attached_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["attached_by"],
            ["app.app_user.id"],
            name=op.f("fk_program_discount_attached_by"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["discount_id"],
            ["app.discount.id"],
            name="fk_program_discount_discount",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["program_id"],
            ["app.program.id"],
            name="fk_program_discount_program",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("program_id", "discount_id", name=op.f("pk_program_discount")),
        schema="app",
    )
    op.create_index(
        "ix_program_discount_discount",
        "program_discount",
        ["discount_id"],
        unique=False,
        schema="app",
    )
    op.create_table(
        "student_guardian",
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=False),
        sa.Column("relationship", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["app.parent.id"],
            name=op.f("fk_student_guardian_parent_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["app.student.id"],
            name=op.f("fk_student_guardian_student_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("student_id", "parent_id", name=op.f("pk_student_guardian")),
        schema="app",
    )
    op.create_index(
        "ix_student_guardian_parent", "student_guardian", ["parent_id"], unique=False, schema="app"
    )
    op.create_table(
        "conducted_class",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("classroom_id", sa.Uuid(), nullable=False),
        sa.Column("class_date", sa.Date(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("substitute_teacher_id", sa.Uuid(), nullable=True),
        sa.Column("lesson_summary", sa.Text(), nullable=True),
        sa.Column("homework_media_id", sa.Uuid(), nullable=True),
        sa.Column("recorded_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(
            ["classroom_id"],
            ["app.classroom.id"],
            name="fk_conducted_class_classroom",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["homework_media_id"],
            ["app.media_object.id"],
            name=op.f("fk_conducted_class_homework_media_id"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["recorded_by"],
            ["app.app_user.id"],
            name=op.f("fk_conducted_class_recorded_by"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["substitute_teacher_id"],
            ["app.teacher.id"],
            name="fk_conducted_class_substitute",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conducted_class")),
        sa.UniqueConstraint(
            "classroom_id", "class_date", "start_time", name="uq_conducted_class_session"
        ),
        schema="app",
    )
    op.create_index(
        "ix_conducted_class_date", "conducted_class", ["class_date"], unique=False, schema="app"
    )
    op.create_index(
        "ix_conducted_class_substitute",
        "conducted_class",
        ["substitute_teacher_id"],
        unique=False,
        schema="app",
    )
    op.create_table(
        "donation_schedule_item",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("donation_schedule_id", sa.Uuid(), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.Column("status", enum("schedule_item_status"), server_default="pending", nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(
            ["donation_schedule_id"],
            ["app.donation_schedule.id"],
            name=op.f("fk_donation_schedule_item_donation_schedule_id"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_donation_schedule_item")),
        sa.UniqueConstraint("donation_schedule_id", "due_on", name="uq_schedule_item_day"),
        schema="app",
    )
    op.create_index(
        "ix_schedule_item_due",
        "donation_schedule_item",
        ["due_on"],
        unique=False,
        schema="app",
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_table(
        "product_partner",
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("partner_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["partner_id"],
            ["app.partner.id"],
            name=op.f("fk_product_partner_partner_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["app.product.id"],
            name=op.f("fk_product_partner_product_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("product_id", "partner_id", name=op.f("pk_product_partner")),
        schema="app",
    )
    op.create_index(
        "ix_product_partner_partner", "product_partner", ["partner_id"], unique=False, schema="app"
    )
    op.create_table(
        "student_application",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("program_id", sa.Uuid(), nullable=False),
        sa.Column("start_year", sa.SmallInteger(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=False),
        sa.Column("application_type", enum("application_type"), nullable=False),
        sa.Column("status", enum("application_status"), server_default="created", nullable=False),
        sa.Column("consented", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("consented_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("financial_aid_application_id", sa.Uuid(), nullable=True),
        sa.Column("assessment_teacher_id", sa.Uuid(), nullable=True),
        sa.Column(
            "assessment_complete", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("passed_assessment", sa.Boolean(), nullable=True),
        sa.Column("assessment_notes", sa.Text(), nullable=True),
        sa.Column(
            "book_fee_exemption", enum("book_fee_exemption"), server_default="none", nullable=False
        ),
        sa.Column("applied_discount_id", sa.Uuid(), nullable=True),
        sa.Column(
            "discount_percent_applied",
            sa.SmallInteger(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("stripe_account_ref", sa.Uuid(), nullable=True),
        sa.Column("stripe_payment_method_id", sa.String(length=255), nullable=True),
        sa.Column("payment_method_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "status NOT IN ('approved','rejected') OR decided_at IS NOT NULL",
            name=op.f("ck_application_decided"),
        ),
        sa.CheckConstraint(
            "status NOT IN ('created','submitted') OR decided_at IS NULL",
            name=op.f("ck_application_undecided"),
        ),
        sa.CheckConstraint(
            "status NOT IN ('submitted','approved','rejected') OR submitted_at IS NOT NULL",
            name=op.f("ck_application_submitted_at"),
        ),
        sa.CheckConstraint(
            "(stripe_payment_method_id IS NULL) = (stripe_account_ref IS NULL)",
            name=op.f("ck_application_pm_account"),
        ),
        sa.CheckConstraint(
            "consented = (consented_at IS NOT NULL)", name=op.f("ck_application_consented_at")
        ),
        sa.CheckConstraint(
            "discount_percent_applied BETWEEN 0 AND 100", name=op.f("ck_application_discount_range")
        ),
        sa.CheckConstraint(
            "submitted_at IS NULL OR consented", name=op.f("ck_application_consent_before_submit")
        ),
        sa.ForeignKeyConstraint(
            ["applied_discount_id"],
            ["app.discount.id"],
            name="fk_application_discount",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["assessment_teacher_id"],
            ["app.teacher.id"],
            name="fk_application_assessor",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["decided_by"],
            ["app.app_user.id"],
            name=op.f("fk_student_application_decided_by"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["financial_aid_application_id", "parent_id", "start_year"],
            [
                "app.financial_aid_application.id",
                "app.financial_aid_application.parent_id",
                "app.financial_aid_application.start_year",
            ],
            name="fk_application_aid",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["app.parent.id"],
            name=op.f("fk_student_application_parent_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["program_id", "start_year"],
            ["app.program.id", "app.program.start_year"],
            name="fk_application_program",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["stripe_account_ref"],
            ["app.stripe_account.id"],
            name="fk_application_stripe_account",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["student_id", "parent_id"],
            ["app.student_guardian.student_id", "app.student_guardian.parent_id"],
            name="fk_application_guardian",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["app.student.id"],
            name=op.f("fk_student_application_student_id"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_student_application")),
        sa.UniqueConstraint("id", "program_id", name="uq_application_id_program"),
        sa.UniqueConstraint(
            "id", "student_id", "program_id", name="uq_application_id_student_program"
        ),
        schema="app",
    )
    op.create_index(
        "ix_application_aid",
        "student_application",
        ["financial_aid_application_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_application_assessor",
        "student_application",
        ["assessment_teacher_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_application_discount",
        "student_application",
        ["applied_discount_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_application_guardian",
        "student_application",
        ["student_id", "parent_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_application_parent",
        "student_application",
        ["parent_id", "created_at"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_application_parent_status",
        "student_application",
        ["parent_id", "status"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_application_program", "student_application", ["program_id"], unique=False, schema="app"
    )
    op.create_index(
        "ix_application_status",
        "student_application",
        ["status", "created_at"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_application_stripe_account",
        "student_application",
        ["stripe_account_ref"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "uq_application_live",
        "student_application",
        ["student_id", "program_id"],
        unique=True,
        schema="app",
        postgresql_where=sa.text("status IN ('created', 'submitted', 'approved')"),
    )
    op.create_table(
        "attendance",
        sa.Column("conducted_class_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("status", enum("attendance_status"), nullable=False),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("recorded_by", sa.Uuid(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["conducted_class_id"],
            ["app.conducted_class.id"],
            name="fk_attendance_class",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["recorded_by"],
            ["app.app_user.id"],
            name=op.f("fk_attendance_recorded_by"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["app.student.id"],
            name=op.f("fk_attendance_student_id"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("conducted_class_id", "student_id", name=op.f("pk_attendance")),
        schema="app",
    )
    op.create_index(
        "ix_attendance_student", "attendance", ["student_id"], unique=False, schema="app"
    )
    op.create_table(
        "book_fee",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("program_id", sa.Uuid(), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.CHAR(length=3), nullable=False),
        sa.Column("status", enum("book_fee_status"), server_default="pending", nullable=False),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("settled_by", sa.Uuid(), nullable=True),
        sa.Column("settle_note", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint("currency = 'cad'", name=op.f("ck_book_fee_currency")),
        sa.CheckConstraint(
            "status IN ('pending','payment_failed','void') OR settled_at IS NOT NULL",
            name=op.f("ck_book_fee_settled"),
        ),
        sa.CheckConstraint(
            "status NOT IN ('pending','payment_failed') OR settled_at IS NULL",
            name=op.f("ck_book_fee_unsettled"),
        ),
        sa.CheckConstraint("amount_minor >= 0", name=op.f("ck_book_fee_amount")),
        sa.ForeignKeyConstraint(
            ["application_id", "student_id", "program_id"],
            [
                "app.student_application.id",
                "app.student_application.student_id",
                "app.student_application.program_id",
            ],
            name="fk_book_fee_application",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["settled_by"],
            ["app.app_user.id"],
            name=op.f("fk_book_fee_settled_by"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_book_fee")),
        sa.UniqueConstraint("application_id", name=op.f("uq_book_fee_application_id")),
        schema="app",
    )
    op.create_index("ix_book_fee_program", "book_fee", ["program_id"], unique=False, schema="app")
    op.create_index(
        "ix_book_fee_status", "book_fee", ["status", "created_at"], unique=False, schema="app"
    )
    op.create_index(
        "uq_book_fee_student_program",
        "book_fee",
        ["student_id", "program_id"],
        unique=True,
        schema="app",
        postgresql_where=sa.text("status <> 'void'"),
    )
    op.create_table(
        "enrollment",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("program_id", sa.Uuid(), nullable=False),
        sa.Column("classroom_id", sa.Uuid(), nullable=False),
        sa.Column("application_id", sa.Uuid(), nullable=True),
        sa.Column(
            "status",
            enum("enrollment_status"),
            server_default="pending_confirmation",
            nullable=False,
        ),
        sa.Column("enrolled_on", sa.Date(), nullable=False),
        sa.Column("dropped_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "(status = 'dropped') = (dropped_at IS NOT NULL)", name=op.f("ck_enrollment_dropped")
        ),
        sa.ForeignKeyConstraint(
            ["application_id", "student_id", "program_id"],
            [
                "app.student_application.id",
                "app.student_application.student_id",
                "app.student_application.program_id",
            ],
            name="fk_enrollment_application",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["classroom_id", "program_id"],
            ["app.classroom.id", "app.classroom.program_id"],
            name="fk_enrollment_classroom",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["program_id"], ["app.program.id"], name="fk_enrollment_program", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["app.student.id"],
            name=op.f("fk_enrollment_student_id"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_enrollment")),
        sa.UniqueConstraint("id", "student_id", name="uq_enrollment_id_student"),
        schema="app",
    )
    op.create_index(
        "ix_enrollment_application", "enrollment", ["application_id"], unique=False, schema="app"
    )
    op.create_index(
        "ix_enrollment_classroom_status",
        "enrollment",
        ["classroom_id", "status"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_enrollment_program_student",
        "enrollment",
        ["program_id", "student_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_enrollment_student", "enrollment", ["student_id", "status"], unique=False, schema="app"
    )
    op.create_index(
        "uq_enrollment_application_live",
        "enrollment",
        ["application_id"],
        unique=True,
        schema="app",
        postgresql_where=sa.text("status <> 'dropped'"),
    )
    op.create_index(
        "uq_enrollment_live",
        "enrollment",
        ["student_id", "program_id"],
        unique=True,
        schema="app",
        postgresql_where=sa.text("status <> 'dropped'"),
    )
    op.create_table(
        "waitlist_entry",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("program_id", sa.Uuid(), nullable=False),
        sa.Column("status", enum("waitlist_status"), server_default="waiting", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(
            ["application_id", "program_id"],
            ["app.student_application.id", "app.student_application.program_id"],
            name="fk_waitlist_application",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_waitlist_entry")),
        sa.UniqueConstraint("application_id", name=op.f("uq_waitlist_entry_application_id")),
        schema="app",
    )
    op.create_index(
        "ix_waitlist_program_fifo",
        "waitlist_entry",
        ["program_id", "status", "created_at"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_waitlist_status", "waitlist_entry", ["status", "created_at"], unique=False, schema="app"
    )
    op.create_table(
        "cancellation_request",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("enrollment_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=False),
        sa.Column("status", enum("request_status"), server_default="pending", nullable=False),
        sa.Column("reason", sa.String(length=1000), nullable=True),
        sa.Column("decision_reason", sa.String(length=1000), nullable=True),
        sa.Column(
            "requested_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "(status = 'pending') = (decided_at IS NULL)", name=op.f("ck_cancellation_decided")
        ),
        sa.ForeignKeyConstraint(
            ["decided_by"],
            ["app.app_user.id"],
            name=op.f("fk_cancellation_request_decided_by"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["enrollment_id", "student_id"],
            ["app.enrollment.id", "app.enrollment.student_id"],
            name="fk_cancellation_student",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["student_id", "parent_id"],
            ["app.student_guardian.student_id", "app.student_guardian.parent_id"],
            name="fk_cancellation_guardian",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cancellation_request")),
        schema="app",
    )
    op.create_index(
        "ix_cancellation_enrollment",
        "cancellation_request",
        ["enrollment_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_cancellation_guardian",
        "cancellation_request",
        ["student_id", "parent_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_cancellation_parent",
        "cancellation_request",
        ["parent_id", "requested_at"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_cancellation_status",
        "cancellation_request",
        ["status", "requested_at"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "uq_cancellation_pending",
        "cancellation_request",
        ["enrollment_id"],
        unique=True,
        schema="app",
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_table(
        "payment_attempt",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("stripe_account_ref", sa.Uuid(), nullable=False),
        sa.Column("kind", enum("attempt_kind"), nullable=False),
        sa.Column("book_fee_id", sa.Uuid(), nullable=True),
        sa.Column("donation_schedule_item_id", sa.Uuid(), nullable=True),
        sa.Column("donation_schedule_id", sa.Uuid(), nullable=True),
        sa.Column("product_id", sa.Uuid(), nullable=True),
        sa.Column("student_application_id", sa.Uuid(), nullable=True),
        sa.Column("payer_app_user_id", sa.Uuid(), nullable=True),
        sa.Column("guest_email", sa.String(length=320), nullable=True),
        sa.Column("guest_locale", sa.String(length=8), nullable=True),
        sa.Column("stripe_customer_ref", sa.Uuid(), nullable=True),
        sa.Column("status", enum("attempt_status"), server_default="pending", nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=True),
        sa.Column("currency", sa.CHAR(length=3), nullable=True),
        sa.Column(
            "amount_received_minor", sa.BigInteger(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column(
            "amount_refunded_minor", sa.BigInteger(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column("key_generation", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("stripe_request", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("stripe_checkout_session_id", sa.String(length=255), nullable=True),
        sa.Column("stripe_payment_intent_id", sa.String(length=255), nullable=True),
        sa.Column("stripe_setup_intent_id", sa.String(length=255), nullable=True),
        sa.Column("stripe_charge_id", sa.String(length=255), nullable=True),
        sa.Column("stripe_payment_method_id", sa.String(length=255), nullable=True),
        sa.Column("last_error_code", sa.String(length=64), nullable=True),
        sa.Column("last_decline_code", sa.String(length=64), nullable=True),
        sa.Column("needs_review", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("review_reason", sa.String(length=64), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("correlation_id", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "(kind = 'setup') = (amount_minor IS NULL)", name=op.f("ck_attempt_amount_setup")
        ),
        sa.CheckConstraint(
            "amount_minor IS NULL OR (amount_minor > 0 AND currency = 'cad')",
            name=op.f("ck_attempt_amount"),
        ),
        sa.CheckConstraint(
            "guest_email IS NULL OR kind = 'donation'", name=op.f("ck_attempt_guest_one_time")
        ),
        sa.CheckConstraint(
            "guest_locale IS NULL OR (guest_email IS NOT NULL AND guest_locale IN ('en','ar'))",
            name=op.f("ck_attempt_guest_locale"),
        ),
        sa.CheckConstraint(
            "kind <> 'scheduled_donation' OR donation_schedule_item_id IS NOT NULL",
            name=op.f("ck_attempt_schedule_item"),
        ),
        sa.CheckConstraint(
            "kind <> 'setup' OR student_application_id IS NOT NULL OR donation_schedule_id"
            " IS NOT NULL",
            name=op.f("ck_attempt_setup_subject"),
        ),
        sa.CheckConstraint(
            "kind NOT IN ('book_fee_offsession','book_fee_checkout') OR book_fee_id IS NOT NULL",
            name=op.f("ck_attempt_book_fee"),
        ),
        sa.CheckConstraint(
            "kind NOT IN ('donation','donation_subscription','membership_subscription') OR"
            " product_id IS NOT NULL",
            name=op.f("ck_attempt_product"),
        ),
        sa.CheckConstraint(
            "(payer_app_user_id IS NULL) = (guest_email IS NOT NULL)",
            name=op.f("ck_attempt_payer_or_guest"),
        ),
        sa.CheckConstraint(
            "amount_received_minor >= 0 AND amount_refunded_minor >= 0 AND"
            " amount_refunded_minor <= amount_received_minor",
            name=op.f("ck_attempt_counters"),
        ),
        sa.CheckConstraint(
            "guest_email IS NULL OR guest_email = lower(guest_email)",
            name=op.f("ck_attempt_guest_email"),
        ),
        sa.CheckConstraint(
            "num_nonnulls(book_fee_id, donation_schedule_item_id, donation_schedule_id,"
            " product_id, student_application_id) = 1",
            name=op.f("ck_attempt_one_subject"),
        ),
        sa.ForeignKeyConstraint(
            ["book_fee_id"], ["app.book_fee.id"], name="fk_attempt_book_fee", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["donation_schedule_id"],
            ["app.donation_schedule.id"],
            name=op.f("fk_payment_attempt_donation_schedule_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["donation_schedule_item_id"],
            ["app.donation_schedule_item.id"],
            name=op.f("fk_payment_attempt_donation_schedule_item_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["payer_app_user_id"],
            ["app.app_user.id"],
            name=op.f("fk_payment_attempt_payer_app_user_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["product_id", "stripe_account_ref"],
            ["app.product.id", "app.product.stripe_account_ref"],
            name="fk_attempt_product",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["stripe_account_ref"],
            ["app.stripe_account.id"],
            name=op.f("fk_payment_attempt_stripe_account_ref"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["stripe_customer_ref", "stripe_account_ref"],
            ["app.stripe_customer.id", "app.stripe_customer.stripe_account_ref"],
            name="fk_attempt_customer",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["student_application_id"],
            ["app.student_application.id"],
            name="fk_attempt_application",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payment_attempt")),
        sa.UniqueConstraint("id", "stripe_account_ref", name="uq_attempt_id_account"),
        sa.UniqueConstraint("idempotency_key", name=op.f("uq_payment_attempt_idempotency_key")),
        sa.UniqueConstraint(
            "stripe_account_ref", "stripe_checkout_session_id", name="uq_attempt_cs"
        ),
        sa.UniqueConstraint("stripe_account_ref", "stripe_payment_intent_id", name="uq_attempt_pi"),
        sa.UniqueConstraint("stripe_account_ref", "stripe_setup_intent_id", name="uq_attempt_seti"),
        schema="app",
    )
    op.create_index(
        "ix_attempt_account", "payment_attempt", ["stripe_account_ref"], unique=False, schema="app"
    )
    op.create_index(
        "ix_attempt_application",
        "payment_attempt",
        ["student_application_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_attempt_book_fee", "payment_attempt", ["book_fee_id"], unique=False, schema="app"
    )
    op.create_index(
        "ix_attempt_charge",
        "payment_attempt",
        ["stripe_account_ref", "stripe_charge_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_attempt_customer",
        "payment_attempt",
        ["stripe_customer_ref"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_attempt_payer",
        "payment_attempt",
        ["payer_app_user_id", "created_at"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_attempt_product", "payment_attempt", ["product_id"], unique=False, schema="app"
    )
    op.create_index(
        "ix_attempt_schedule",
        "payment_attempt",
        ["donation_schedule_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_attempt_schedule_item",
        "payment_attempt",
        ["donation_schedule_item_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_attempt_status", "payment_attempt", ["status", "updated_at"], unique=False, schema="app"
    )
    op.create_index(
        "uq_attempt_live_book_fee",
        "payment_attempt",
        ["book_fee_id"],
        unique=True,
        schema="app",
        postgresql_where=sa.text(
            "status IN ('pending', 'open', 'requires_action', 'processing', 'succeeded')"
        ),
    )
    op.create_index(
        "uq_attempt_live_product",
        "payment_attempt",
        ["product_id", "payer_app_user_id"],
        unique=True,
        schema="app",
        postgresql_where=sa.text("status IN ('pending', 'open', 'requires_action', 'processing')"),
    )
    op.create_index(
        "uq_attempt_live_schedule_item",
        "payment_attempt",
        ["donation_schedule_item_id"],
        unique=True,
        schema="app",
        postgresql_where=sa.text(
            "status IN ('pending', 'open', 'requires_action', 'processing', 'succeeded')"
        ),
    )
    op.create_table(
        "stripe_subscription",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("stripe_account_ref", sa.Uuid(), nullable=False),
        sa.Column("kind", enum("subscription_kind"), nullable=False),
        sa.Column("stripe_customer_ref", sa.Uuid(), nullable=False),
        sa.Column("enrollment_id", sa.Uuid(), nullable=True),
        sa.Column("product_id", sa.Uuid(), nullable=True),
        sa.Column("origin", sa.String(length=16), nullable=False),
        sa.Column("status", enum("subscription_status"), nullable=False),
        sa.Column("stripe_status", sa.String(length=32), nullable=True),
        sa.Column("stripe_subscription_id", sa.String(length=255), nullable=True),
        sa.Column("amount_minor", sa.BigInteger(), nullable=True),
        sa.Column("currency", sa.CHAR(length=3), nullable=True),
        sa.Column("billing_interval", enum("billing_interval"), nullable=True),
        sa.Column("applied_discount_id", sa.Uuid(), nullable=True),
        sa.Column(
            "discount_percent", sa.SmallInteger(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("stripe_coupon_id", sa.String(length=255), nullable=True),
        sa.Column("start_on", sa.Date(), nullable=True),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "cancel_at_period_end", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("canceled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("latest_invoice_id", sa.String(length=255), nullable=True),
        sa.Column("last_paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("idempotency_key", sa.String(length=255), nullable=True),
        sa.Column("created_from_attempt_id", sa.Uuid(), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("correlation_id", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "(kind = 'tuition') = (enrollment_id IS NOT NULL)",
            name=op.f("ck_subscription_tuition_enrollment"),
        ),
        sa.CheckConstraint(
            "amount_minor IS NULL OR (amount_minor >= 0 AND currency = 'cad')",
            name=op.f("ck_subscription_amount"),
        ),
        sa.CheckConstraint(
            "kind = 'tuition' OR applied_discount_id IS NULL",
            name=op.f("ck_subscription_discount_tuition"),
        ),
        sa.CheckConstraint(
            "kind = 'tuition' OR product_id IS NOT NULL OR origin = 'external'",
            name=op.f("ck_subscription_product"),
        ),
        sa.CheckConstraint("origin IN ('app','external')", name=op.f("ck_subscription_origin")),
        sa.CheckConstraint(
            "status <> 'scheduled' OR start_on IS NOT NULL", name=op.f("ck_subscription_start_on")
        ),
        sa.CheckConstraint(
            "status IN ('scheduled','creating','canceled') OR stripe_subscription_id IS NOT NULL",
            name=op.f("ck_subscription_stripe_id"),
        ),
        sa.CheckConstraint(
            "discount_percent BETWEEN 0 AND 100", name=op.f("ck_subscription_discount")
        ),
        sa.ForeignKeyConstraint(
            ["applied_discount_id"],
            ["app.discount.id"],
            name="fk_subscription_discount",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_from_attempt_id", "stripe_account_ref"],
            ["app.payment_attempt.id", "app.payment_attempt.stripe_account_ref"],
            name="fk_subscription_attempt",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["enrollment_id"],
            ["app.enrollment.id"],
            name="fk_subscription_enrollment",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["product_id", "stripe_account_ref"],
            ["app.product.id", "app.product.stripe_account_ref"],
            name="fk_subscription_product",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["stripe_account_ref"],
            ["app.stripe_account.id"],
            name=op.f("fk_stripe_subscription_stripe_account_ref"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["stripe_customer_ref", "stripe_account_ref"],
            ["app.stripe_customer.id", "app.stripe_customer.stripe_account_ref"],
            name="fk_subscription_customer",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stripe_subscription")),
        sa.UniqueConstraint("id", "stripe_account_ref", name="uq_subscription_id_account"),
        sa.UniqueConstraint("idempotency_key", name=op.f("uq_stripe_subscription_idempotency_key")),
        sa.UniqueConstraint(
            "stripe_account_ref", "stripe_subscription_id", name="uq_subscription_stripe_id"
        ),
        schema="app",
    )
    op.create_index(
        "ix_subscription_account",
        "stripe_subscription",
        ["stripe_account_ref"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_subscription_attempt",
        "stripe_subscription",
        ["created_from_attempt_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_subscription_customer",
        "stripe_subscription",
        ["stripe_customer_ref"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_subscription_discount",
        "stripe_subscription",
        ["applied_discount_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_subscription_enrollment",
        "stripe_subscription",
        ["enrollment_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_subscription_kind_status",
        "stripe_subscription",
        ["kind", "status"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_subscription_product", "stripe_subscription", ["product_id"], unique=False, schema="app"
    )
    op.create_index(
        "ix_subscription_scheduled",
        "stripe_subscription",
        ["status", "start_on"],
        unique=False,
        schema="app",
        postgresql_where=sa.text("status = 'scheduled'"),
    )
    op.create_index(
        "uq_subscription_live_enrollment",
        "stripe_subscription",
        ["enrollment_id"],
        unique=True,
        schema="app",
        postgresql_where=sa.text("status NOT IN ('canceled', 'incomplete_expired')"),
    )
    op.create_index(
        "uq_subscription_live_membership",
        "stripe_subscription",
        ["stripe_customer_ref"],
        unique=True,
        schema="app",
        postgresql_where=sa.text(
            "kind = 'membership' AND status NOT IN ('canceled', 'incomplete_expired')"
        ),
    )
    op.create_table(
        "tax_receipt",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("receipt_number", sa.String(length=32), nullable=False),
        sa.Column("type", enum("receipt_type"), nullable=False),
        sa.Column("tax_year", sa.SmallInteger(), nullable=False),
        sa.Column("app_user_id", sa.Uuid(), nullable=True),
        sa.Column("stripe_account_ref", sa.Uuid(), nullable=False),
        sa.Column("payment_attempt_id", sa.Uuid(), nullable=True),
        sa.Column("stripe_invoice_id", sa.String(length=255), nullable=True),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.CHAR(length=3), nullable=False),
        sa.Column("donation_count", sa.SmallInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column("donor_name", sa.String(length=200), nullable=False),
        sa.Column("donor_address", sa.String(length=500), nullable=False),
        sa.Column("status", enum("receipt_status"), server_default="issued", nullable=False),
        sa.Column("replaces_receipt_id", sa.Uuid(), nullable=True),
        sa.Column("pdf_media_id", sa.Uuid(), nullable=True),
        sa.Column(
            "issued_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(status = 'voided') = (voided_at IS NOT NULL)", name=op.f("ck_receipt_voided")
        ),
        sa.CheckConstraint("amount_minor > 0 AND currency = 'cad'", name=op.f("ck_receipt_amount")),
        sa.CheckConstraint(
            "app_user_id IS NOT NULL OR (type = 'individual' AND payment_attempt_id IS NOT NULL)",
            name=op.f("ck_receipt_guest"),
        ),
        sa.CheckConstraint(
            "type = 'aggregate' OR num_nonnulls(payment_attempt_id, stripe_invoice_id) = 1",
            name=op.f("ck_receipt_source"),
        ),
        sa.CheckConstraint(
            "type = 'individual' OR (payment_attempt_id IS NULL AND stripe_invoice_id IS NULL)",
            name=op.f("ck_receipt_aggregate_source"),
        ),
        sa.ForeignKeyConstraint(
            ["app_user_id"],
            ["app.app_user.id"],
            name=op.f("fk_tax_receipt_app_user_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["payment_attempt_id", "stripe_account_ref"],
            ["app.payment_attempt.id", "app.payment_attempt.stripe_account_ref"],
            name="fk_receipt_attempt",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["pdf_media_id"],
            ["app.media_object.id"],
            name=op.f("fk_tax_receipt_pdf_media_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["replaces_receipt_id"],
            ["app.tax_receipt.id"],
            name=op.f("fk_tax_receipt_replaces_receipt_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["stripe_account_ref"],
            ["app.stripe_account.id"],
            name=op.f("fk_tax_receipt_stripe_account_ref"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tax_year"],
            ["app.receipt_counter.tax_year"],
            name=op.f("fk_tax_receipt_tax_year"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tax_receipt")),
        sa.UniqueConstraint(
            "id", "type", "app_user_id", "tax_year", name="uq_receipt_aggregate_key"
        ),
        sa.UniqueConstraint("receipt_number", name=op.f("uq_tax_receipt_receipt_number")),
        schema="app",
    )
    op.create_index(
        "ix_receipt_account_invoice",
        "tax_receipt",
        ["stripe_account_ref", "stripe_invoice_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_receipt_attempt", "tax_receipt", ["payment_attempt_id"], unique=False, schema="app"
    )
    op.create_index(
        "ix_receipt_replaces", "tax_receipt", ["replaces_receipt_id"], unique=False, schema="app"
    )
    op.create_index(
        "ix_receipt_user_year",
        "tax_receipt",
        ["app_user_id", "tax_year"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "uq_receipt_aggregate_issued",
        "tax_receipt",
        ["app_user_id", "tax_year", "type"],
        unique=True,
        schema="app",
        postgresql_where=sa.text("type = 'aggregate' AND status = 'issued'"),
    )
    op.create_index(
        "uq_receipt_attempt",
        "tax_receipt",
        ["payment_attempt_id"],
        unique=True,
        schema="app",
        postgresql_where=sa.text("status = 'issued'"),
    )
    op.create_index(
        "uq_receipt_invoice",
        "tax_receipt",
        ["stripe_account_ref", "stripe_invoice_id"],
        unique=True,
        schema="app",
        postgresql_where=sa.text("status = 'issued'"),
    )
    op.create_table(
        "dispute",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("stripe_account_ref", sa.Uuid(), nullable=False),
        sa.Column("stripe_dispute_id", sa.String(length=255), nullable=False),
        sa.Column("stripe_charge_id", sa.String(length=255), nullable=False),
        sa.Column("payment_attempt_id", sa.Uuid(), nullable=True),
        sa.Column("stripe_subscription_ref", sa.Uuid(), nullable=True),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.CHAR(length=3), nullable=False),
        sa.Column("status", enum("dispute_status"), nullable=False),
        sa.Column("stripe_status_raw", sa.String(length=32), nullable=True),
        sa.Column("reason", sa.String(length=64), nullable=True),
        sa.Column("evidence_due_by", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("amount_minor > 0 AND currency = 'cad'", name=op.f("ck_dispute_amount")),
        sa.ForeignKeyConstraint(
            ["payment_attempt_id", "stripe_account_ref"],
            ["app.payment_attempt.id", "app.payment_attempt.stripe_account_ref"],
            name="fk_dispute_attempt",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["stripe_account_ref"],
            ["app.stripe_account.id"],
            name=op.f("fk_dispute_stripe_account_ref"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["stripe_subscription_ref", "stripe_account_ref"],
            ["app.stripe_subscription.id", "app.stripe_subscription.stripe_account_ref"],
            name="fk_dispute_subscription",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dispute")),
        sa.UniqueConstraint("stripe_account_ref", "stripe_dispute_id", name="uq_dispute_stripe_id"),
        schema="app",
    )
    op.create_index(
        "ix_dispute_account", "dispute", ["stripe_account_ref"], unique=False, schema="app"
    )
    op.create_index(
        "ix_dispute_attempt", "dispute", ["payment_attempt_id"], unique=False, schema="app"
    )
    op.create_index(
        "ix_dispute_subscription",
        "dispute",
        ["stripe_subscription_ref"],
        unique=False,
        schema="app",
    )
    op.create_table(
        "membership",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("app_user_id", sa.Uuid(), nullable=False),
        sa.Column("membership_code", sa.String(length=32), nullable=False),
        sa.Column("membership_type", enum("membership_type"), nullable=False),
        sa.Column("status", enum("membership_status"), nullable=False),
        sa.Column("stripe_subscription_ref", sa.Uuid(), nullable=True),
        sa.Column("source_application_id", sa.Uuid(), nullable=True),
        sa.Column("started_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "membership_code ~ '^SBLL[A-Z]{2,}[0-9]{2}[0-9]{5,}$'", name=op.f("ck_membership_code")
        ),
        sa.CheckConstraint(
            "ends_on IS NULL OR ends_on >= started_on", name=op.f("ck_membership_dates")
        ),
        sa.ForeignKeyConstraint(
            ["app_user_id"],
            ["app.app_user.id"],
            name=op.f("fk_membership_app_user_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_application_id"],
            ["app.membership_application.id"],
            name=op.f("fk_membership_source_application_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["stripe_subscription_ref"],
            ["app.stripe_subscription.id"],
            name=op.f("fk_membership_stripe_subscription_ref"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_membership")),
        sa.UniqueConstraint("membership_code", name=op.f("uq_membership_membership_code")),
        sa.UniqueConstraint(
            "stripe_subscription_ref", name=op.f("uq_membership_stripe_subscription_ref")
        ),
        schema="app",
    )
    op.create_index(
        "ix_membership_application",
        "membership",
        ["source_application_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_membership_status", "membership", ["status", "ends_on"], unique=False, schema="app"
    )
    op.create_index("ix_membership_user", "membership", ["app_user_id"], unique=False, schema="app")
    op.create_index(
        "uq_membership_current",
        "membership",
        ["app_user_id"],
        unique=True,
        schema="app",
        postgresql_where=sa.text("status <> 'ended'"),
    )
    op.create_table(
        "refund",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("stripe_account_ref", sa.Uuid(), nullable=False),
        sa.Column("stripe_refund_id", sa.String(length=255), nullable=False),
        sa.Column("stripe_charge_id", sa.String(length=255), nullable=False),
        sa.Column("payment_attempt_id", sa.Uuid(), nullable=True),
        sa.Column("stripe_subscription_ref", sa.Uuid(), nullable=True),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.CHAR(length=3), nullable=False),
        sa.Column("status", enum("refund_status"), nullable=False),
        sa.Column("reason", sa.String(length=64), nullable=True),
        sa.Column("failure_reason", sa.String(length=64), nullable=True),
        sa.Column("stripe_created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("amount_minor > 0 AND currency = 'cad'", name=op.f("ck_refund_amount")),
        sa.ForeignKeyConstraint(
            ["payment_attempt_id", "stripe_account_ref"],
            ["app.payment_attempt.id", "app.payment_attempt.stripe_account_ref"],
            name="fk_refund_attempt",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["stripe_account_ref"],
            ["app.stripe_account.id"],
            name=op.f("fk_refund_stripe_account_ref"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["stripe_subscription_ref", "stripe_account_ref"],
            ["app.stripe_subscription.id", "app.stripe_subscription.stripe_account_ref"],
            name="fk_refund_subscription",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refund")),
        sa.UniqueConstraint("stripe_account_ref", "stripe_refund_id", name="uq_refund_stripe_id"),
        schema="app",
    )
    op.create_index(
        "ix_refund_account", "refund", ["stripe_account_ref"], unique=False, schema="app"
    )
    op.create_index(
        "ix_refund_attempt", "refund", ["payment_attempt_id"], unique=False, schema="app"
    )
    op.create_index(
        "ix_refund_charge",
        "refund",
        ["stripe_account_ref", "stripe_charge_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_refund_subscription", "refund", ["stripe_subscription_ref"], unique=False, schema="app"
    )
    op.create_table(
        "subscription_cancellation_request",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("app_user_id", sa.Uuid(), nullable=False),
        sa.Column("stripe_subscription_ref", sa.Uuid(), nullable=False),
        sa.Column("status", enum("request_status"), server_default="pending", nullable=False),
        sa.Column("reason", sa.String(length=1000), nullable=True),
        sa.Column("decision_reason", sa.String(length=1000), nullable=True),
        sa.Column(
            "requested_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint(
            "(status = 'pending') = (decided_at IS NULL)", name=op.f("ck_sub_cancellation_decided")
        ),
        sa.ForeignKeyConstraint(
            ["app_user_id"],
            ["app.app_user.id"],
            name=op.f("fk_subscription_cancellation_request_app_user_id"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["decided_by"],
            ["app.app_user.id"],
            name=op.f("fk_subscription_cancellation_request_decided_by"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["stripe_subscription_ref"],
            ["app.stripe_subscription.id"],
            name=op.f("fk_subscription_cancellation_request_stripe_subscription_ref"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_subscription_cancellation_request")),
        schema="app",
    )
    op.create_index(
        "ix_sub_cancellation_status",
        "subscription_cancellation_request",
        ["status", "requested_at"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_sub_cancellation_subscription",
        "subscription_cancellation_request",
        ["stripe_subscription_ref"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_sub_cancellation_user",
        "subscription_cancellation_request",
        ["app_user_id", "requested_at"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "uq_sub_cancellation_pending",
        "subscription_cancellation_request",
        ["stripe_subscription_ref"],
        unique=True,
        schema="app",
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_table(
        "tax_receipt_aggregate_item",
        sa.Column("aggregate_receipt_id", sa.Uuid(), nullable=False),
        sa.Column("receipt_id", sa.Uuid(), nullable=False),
        sa.Column("app_user_id", sa.Uuid(), nullable=False),
        sa.Column("tax_year", sa.SmallInteger(), nullable=False),
        sa.Column(
            "aggregate_type", enum("receipt_type"), server_default="aggregate", nullable=False
        ),
        sa.Column("item_type", enum("receipt_type"), server_default="individual", nullable=False),
        sa.CheckConstraint(
            "aggregate_type = 'aggregate' AND item_type = 'individual'",
            name=op.f("ck_aggregate_item_types"),
        ),
        sa.ForeignKeyConstraint(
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
        sa.ForeignKeyConstraint(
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
        sa.PrimaryKeyConstraint(
            "aggregate_receipt_id", "receipt_id", name=op.f("pk_tax_receipt_aggregate_item")
        ),
        schema="app",
    )
    op.create_index(
        "ix_aggregate_item_receipt",
        "tax_receipt_aggregate_item",
        ["receipt_id"],
        unique=False,
        schema="app",
    )

    # 05 §2: updated_at is set on UPDATE only, so the ETL keeps legacy timestamps on INSERT.
    op.execute(TOUCH_UPDATED_AT)
    for table in TOUCHED_TABLES:
        op.execute(
            f"CREATE TRIGGER touch_updated_at BEFORE UPDATE ON {SCHEMA}.{table} "
            f"FOR EACH ROW EXECUTE FUNCTION {SCHEMA}.touch_updated_at()"
        )

    # 05 §6: member codes; gaps are allowed (DM-7).
    op.execute(f"CREATE SEQUENCE {SCHEMA}.membership_number_seq")

    # 05 §7: audit_event is append-only for the runtime roles; only purge_audit deletes.
    op.execute(f"REVOKE UPDATE, DELETE ON {SCHEMA}.audit_event FROM {RUNTIME_ROLES}")
    op.execute(PURGE_AUDIT)
    op.execute(f"GRANT EXECUTE ON FUNCTION {SCHEMA}.purge_audit(timestamptz) TO app_jobs")


def downgrade() -> None:
    raise NotImplementedError("forward-only: expand, deploy, then contract (05 §7, DM-33)")

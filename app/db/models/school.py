"""Programs and setup of the one school (05 DBML, TableGroup ``school``)."""

import uuid
from datetime import date, datetime, time
from typing import Any

from sqlalchemy import (
    CHAR,
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    PrimaryKeyConstraint,
    SmallInteger,
    String,
    Time,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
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
    DiscountType,
    ProgramStatus,
    ProgramType,
    RecordStatus,
    StripeSyncStatus,
    TermType,
    WeekendDay,
)


class Program(Base):
    __tablename__ = "program"
    __table_args__ = (
        UniqueConstraint(
            "type",
            "weekend_day",
            "start_year",
            name="uq_program_offering",
            postgresql_nulls_not_distinct=True,
        ),
        UniqueConstraint("id", "start_year", name="uq_program_id_year"),
        Index("ix_program_status", "status", "created_at"),
        Index("ix_program_stripe_account", "stripe_account_ref"),
        CheckConstraint(
            "(type = 'weekend') = (weekend_day IS NOT NULL)", name="ck_program_weekend_day"
        ),
        CheckConstraint("end_year >= start_year", name="ck_program_years"),
        CheckConstraint("max_classes > 0", name="ck_program_max_classes"),
        CheckConstraint("price_minor >= 0 AND book_fee_minor >= 0", name="ck_program_amounts"),
        CheckConstraint("currency = 'cad'", name="ck_program_currency"),
        CheckConstraint(
            "status <> 'active' OR stripe_price_id IS NOT NULL", name="ck_program_active_priced"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    type: Mapped[ProgramType] = mapped_column(pg_enum(ProgramType))
    weekend_day: Mapped[WeekendDay | None] = mapped_column(pg_enum(WeekendDay))
    start_year: Mapped[int] = mapped_column(SmallInteger)
    end_year: Mapped[int] = mapped_column(SmallInteger)
    max_classes: Mapped[int] = mapped_column(SmallInteger)
    price_minor: Mapped[int] = mapped_column(BigInteger)
    book_fee_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(CHAR(3))
    status: Mapped[ProgramStatus] = mapped_column(pg_enum(ProgramStatus), server_default="draft")
    stripe_account_ref: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("app.stripe_account.id", ondelete="RESTRICT", name="fk_program_stripe_account"),
    )
    stripe_product_id: Mapped[str | None] = mapped_column(String(255))
    stripe_price_id: Mapped[str | None] = mapped_column(String(255))
    stripe_sync_status: Mapped[StripeSyncStatus] = mapped_column(
        pg_enum(StripeSyncStatus), server_default="pending"
    )
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class AcademicTerm(Base):
    __tablename__ = "academic_term"
    __table_args__ = (
        UniqueConstraint("program_id", "term_type", name="uq_term_program_type"),
        CheckConstraint("end_date > start_date", name="ck_term_dates"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    program_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.program.id", ondelete="CASCADE", name="fk_term_program")
    )
    term_type: Mapped[TermType] = mapped_column(pg_enum(TermType))
    name: Mapped[str] = mapped_column(String(100))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class Schedule(Base):
    __tablename__ = "schedule"
    __table_args__ = (
        CheckConstraint("end_time > start_time", name="ck_schedule_times"),
        CheckConstraint(
            "cardinality(days_of_week) BETWEEN 1 AND 7 AND days_of_week <@"
            " ARRAY[1,2,3,4,5,6,7]::smallint[]",
            name="ck_schedule_days",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    days_of_week: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class Classroom(Base):
    __tablename__ = "classroom"
    __table_args__ = (
        UniqueConstraint("id", "program_id", name="uq_classroom_id_program"),
        UniqueConstraint("program_id", "name", name="uq_classroom_name"),
        Index("ix_classroom_teacher", "teacher_id"),
        Index("ix_classroom_substitute", "substitute_teacher_id"),
        Index("ix_classroom_schedule", "schedule_id"),
        CheckConstraint("capacity > 0", name="ck_classroom_capacity"),
        CheckConstraint(
            "min_age IS NULL OR max_age IS NULL OR min_age <= max_age", name="ck_classroom_ages"
        ),
        CheckConstraint(
            "substitute_teacher_id IS DISTINCT FROM teacher_id", name="ck_classroom_substitute"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    program_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.program.id", ondelete="RESTRICT", name="fk_classroom_program")
    )
    schedule_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.schedule.id", ondelete="RESTRICT", name="fk_classroom_schedule")
    )
    teacher_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.teacher.id", ondelete="RESTRICT", name="fk_classroom_teacher")
    )
    substitute_teacher_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.teacher.id", ondelete="RESTRICT", name="fk_classroom_substitute")
    )
    name: Mapped[str] = mapped_column(String(100))
    capacity: Mapped[int] = mapped_column(SmallInteger)
    min_age: Mapped[int | None] = mapped_column(SmallInteger)
    max_age: Mapped[int | None] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class Discount(Base):
    __tablename__ = "discount"
    __table_args__ = (
        UniqueConstraint("name", name="uq_discount_name"),
        CheckConstraint("jsonb_typeof(params) = 'object'", name="ck_discount_params_object"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    type: Mapped[DiscountType] = mapped_column(pg_enum(DiscountType))
    name: Mapped[str] = mapped_column(String(100))
    params: Mapped[dict[str, Any]] = mapped_column(JSONB)
    priority: Mapped[int] = mapped_column(SmallInteger)
    status: Mapped[RecordStatus] = mapped_column(pg_enum(RecordStatus), server_default="active")
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class ProgramDiscount(Base):
    __tablename__ = "program_discount"
    __table_args__ = (
        PrimaryKeyConstraint("program_id", "discount_id"),
        Index("ix_program_discount_discount", "discount_id"),
    )

    program_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.program.id", ondelete="CASCADE", name="fk_program_discount_program")
    )
    discount_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.discount.id", ondelete="CASCADE", name="fk_program_discount_discount")
    )
    attached_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    attached_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

"""Applications, placement, classes, aid and fees (05 DBML, TableGroup ``enrolment``)."""

import uuid
from datetime import date, datetime, time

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
    PrimaryKeyConstraint,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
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
    AidStatus,
    ApplicationStatus,
    ApplicationType,
    AttendanceStatus,
    BookFeeExemption,
    BookFeeStatus,
    EnrollmentStatus,
    RequestStatus,
    WaitlistStatus,
)


class StudentApplication(Base):
    __tablename__ = "student_application"
    __table_args__ = (
        ForeignKeyConstraint(
            ["program_id", "start_year"],
            ["app.program.id", "app.program.start_year"],
            name="fk_application_program",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["student_id", "parent_id"],
            ["app.student_guardian.student_id", "app.student_guardian.parent_id"],
            name="fk_application_guardian",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["financial_aid_application_id", "parent_id", "start_year"],
            [
                "app.financial_aid_application.id",
                "app.financial_aid_application.parent_id",
                "app.financial_aid_application.start_year",
            ],
            name="fk_application_aid",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("id", "program_id", name="uq_application_id_program"),
        UniqueConstraint(
            "id", "student_id", "program_id", name="uq_application_id_student_program"
        ),
        Index(
            "uq_application_live",
            "student_id",
            "program_id",
            unique=True,
            postgresql_where=text("status IN ('created', 'submitted', 'approved')"),
        ),
        Index("ix_application_status", "status", "created_at"),
        Index("ix_application_parent", "parent_id", "created_at"),
        Index("ix_application_parent_status", "parent_id", "status"),
        Index("ix_application_program", "program_id"),
        Index("ix_application_aid", "financial_aid_application_id"),
        Index("ix_application_assessor", "assessment_teacher_id"),
        Index("ix_application_discount", "applied_discount_id"),
        Index("ix_application_guardian", "student_id", "parent_id"),
        Index("ix_application_stripe_account", "stripe_account_ref"),
        CheckConstraint(
            "discount_percent_applied BETWEEN 0 AND 100", name="ck_application_discount_range"
        ),
        CheckConstraint(
            "submitted_at IS NULL OR consented", name="ck_application_consent_before_submit"
        ),
        CheckConstraint(
            "status NOT IN ('submitted','approved','rejected') OR submitted_at IS NOT NULL",
            name="ck_application_submitted_at",
        ),
        CheckConstraint(
            "consented = (consented_at IS NOT NULL)", name="ck_application_consented_at"
        ),
        CheckConstraint(
            "(stripe_payment_method_id IS NULL) = (stripe_account_ref IS NULL)",
            name="ck_application_pm_account",
        ),
        CheckConstraint(
            "status NOT IN ('approved','rejected') OR decided_at IS NOT NULL",
            name="ck_application_decided",
        ),
        CheckConstraint(
            "status NOT IN ('created','submitted') OR decided_at IS NULL",
            name="ck_application_undecided",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    program_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    start_year: Mapped[int] = mapped_column(SmallInteger)
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.student.id", ondelete="RESTRICT")
    )
    parent_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.parent.id", ondelete="RESTRICT")
    )
    application_type: Mapped[ApplicationType] = mapped_column(pg_enum(ApplicationType))
    status: Mapped[ApplicationStatus] = mapped_column(
        pg_enum(ApplicationStatus), server_default="created"
    )
    consented: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    financial_aid_application_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    assessment_teacher_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.teacher.id", ondelete="RESTRICT", name="fk_application_assessor")
    )
    assessment_complete: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    passed_assessment: Mapped[bool | None] = mapped_column(Boolean)
    assessment_notes: Mapped[str | None] = mapped_column(Text)
    book_fee_exemption: Mapped[BookFeeExemption] = mapped_column(
        pg_enum(BookFeeExemption), server_default="none"
    )
    applied_discount_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.discount.id", ondelete="RESTRICT", name="fk_application_discount")
    )
    discount_percent_applied: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    stripe_account_ref: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey(
            "app.stripe_account.id", ondelete="RESTRICT", name="fk_application_stripe_account"
        ),
    )
    stripe_payment_method_id: Mapped[str | None] = mapped_column(String(255))
    payment_method_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class WaitlistEntry(Base):
    __tablename__ = "waitlist_entry"
    __table_args__ = (
        ForeignKeyConstraint(
            ["application_id", "program_id"],
            ["app.student_application.id", "app.student_application.program_id"],
            name="fk_waitlist_application",
            ondelete="CASCADE",
        ),
        Index("ix_waitlist_program_fifo", "program_id", "status", "created_at"),
        Index("ix_waitlist_status", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    application_id: Mapped[uuid.UUID] = mapped_column(Uuid, unique=True)
    program_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    status: Mapped[WaitlistStatus] = mapped_column(
        pg_enum(WaitlistStatus), server_default="waiting"
    )
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class Enrollment(Base):
    __tablename__ = "enrollment"
    __table_args__ = (
        ForeignKeyConstraint(
            ["classroom_id", "program_id"],
            ["app.classroom.id", "app.classroom.program_id"],
            name="fk_enrollment_classroom",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["application_id", "student_id", "program_id"],
            [
                "app.student_application.id",
                "app.student_application.student_id",
                "app.student_application.program_id",
            ],
            name="fk_enrollment_application",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("id", "student_id", name="uq_enrollment_id_student"),
        Index(
            "uq_enrollment_live",
            "student_id",
            "program_id",
            unique=True,
            postgresql_where=text("status <> 'dropped'"),
        ),
        Index(
            "uq_enrollment_application_live",
            "application_id",
            unique=True,
            postgresql_where=text("status <> 'dropped'"),
        ),
        Index("ix_enrollment_classroom_status", "classroom_id", "status"),
        Index("ix_enrollment_program_student", "program_id", "student_id"),
        Index("ix_enrollment_student", "student_id", "status"),
        Index("ix_enrollment_application", "application_id"),
        CheckConstraint(
            "(status = 'dropped') = (dropped_at IS NOT NULL)", name="ck_enrollment_dropped"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.student.id", ondelete="RESTRICT")
    )
    program_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.program.id", ondelete="RESTRICT", name="fk_enrollment_program")
    )
    classroom_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    application_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    status: Mapped[EnrollmentStatus] = mapped_column(
        pg_enum(EnrollmentStatus), server_default="pending_confirmation"
    )
    enrolled_on: Mapped[date] = mapped_column(Date)
    dropped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class ConductedClass(Base):
    __tablename__ = "conducted_class"
    __table_args__ = (
        UniqueConstraint(
            "classroom_id", "class_date", "start_time", name="uq_conducted_class_session"
        ),
        Index("ix_conducted_class_date", "class_date"),
        Index("ix_conducted_class_substitute", "substitute_teacher_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    classroom_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("app.classroom.id", ondelete="RESTRICT", name="fk_conducted_class_classroom"),
    )
    class_date: Mapped[date] = mapped_column(Date)
    start_time: Mapped[time] = mapped_column(Time)
    substitute_teacher_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("app.teacher.id", ondelete="RESTRICT", name="fk_conducted_class_substitute"),
    )
    lesson_summary: Mapped[str | None] = mapped_column(Text)
    homework_media_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.media_object.id", ondelete="SET NULL")
    )
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class Attendance(Base):
    __tablename__ = "attendance"
    __table_args__ = (
        PrimaryKeyConstraint("conducted_class_id", "student_id"),
        Index("ix_attendance_student", "student_id"),
    )

    conducted_class_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.conducted_class.id", ondelete="CASCADE", name="fk_attendance_class")
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.student.id", ondelete="RESTRICT")
    )
    status: Mapped[AttendanceStatus] = mapped_column(pg_enum(AttendanceStatus))
    notes: Mapped[str | None] = mapped_column(String(500))
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    updated_at: Mapped[datetime] = updated_at()


class FinancialAidApplication(Base):
    __tablename__ = "financial_aid_application"
    __table_args__ = (
        UniqueConstraint("id", "parent_id", "start_year", name="uq_aid_id_parent_year"),
        Index(
            "uq_aid_parent_year",
            "parent_id",
            "start_year",
            unique=True,
            postgresql_where=text("status IN ('submitted', 'approved')"),
        ),
        Index("ix_aid_status", "status", "created_at"),
        Index("ix_aid_parent", "parent_id", "created_at"),
        CheckConstraint(
            "discount_percent_granted IS NULL OR discount_percent_granted BETWEEN 0 AND 100",
            name="ck_aid_percent",
        ),
        CheckConstraint(
            "(status = 'approved') = (discount_percent_granted IS NOT NULL)",
            name="ck_aid_approved_percent",
        ),
        CheckConstraint("(status = 'submitted') = (decided_at IS NULL)", name="ck_aid_decided"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    parent_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.parent.id", ondelete="RESTRICT")
    )
    start_year: Mapped[int] = mapped_column(SmallInteger)
    status: Mapped[AidStatus] = mapped_column(pg_enum(AidStatus), server_default="submitted")
    notes: Mapped[str | None] = mapped_column(Text)
    discount_percent_granted: Mapped[int | None] = mapped_column(SmallInteger)
    decision_reason: Mapped[str | None] = mapped_column(String(500))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class FinancialAidDocument(Base):
    __tablename__ = "financial_aid_document"
    __table_args__ = (Index("ix_aid_document_application", "financial_aid_application_id"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    financial_aid_application_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "app.financial_aid_application.id",
            ondelete="CASCADE",
            name="fk_aid_document_application",
        ),
    )
    media_object_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.media_object.id", ondelete="RESTRICT"), unique=True
    )
    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at()


class BookFee(Base):
    __tablename__ = "book_fee"
    __table_args__ = (
        ForeignKeyConstraint(
            ["application_id", "student_id", "program_id"],
            [
                "app.student_application.id",
                "app.student_application.student_id",
                "app.student_application.program_id",
            ],
            name="fk_book_fee_application",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_book_fee_student_program",
            "student_id",
            "program_id",
            unique=True,
            postgresql_where=text("status <> 'void'"),
        ),
        Index("ix_book_fee_status", "status", "created_at"),
        Index("ix_book_fee_program", "program_id"),
        CheckConstraint("amount_minor >= 0", name="ck_book_fee_amount"),
        CheckConstraint("currency = 'cad'", name="ck_book_fee_currency"),
        CheckConstraint(
            "status IN ('pending','payment_failed','void') OR settled_at IS NOT NULL",
            name="ck_book_fee_settled",
        ),
        CheckConstraint(
            "status NOT IN ('pending','payment_failed') OR settled_at IS NULL",
            name="ck_book_fee_unsettled",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    application_id: Mapped[uuid.UUID] = mapped_column(Uuid, unique=True)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    program_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(CHAR(3))
    status: Mapped[BookFeeStatus] = mapped_column(pg_enum(BookFeeStatus), server_default="pending")
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    settled_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    settle_note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class CancellationRequest(Base):
    __tablename__ = "cancellation_request"
    __table_args__ = (
        ForeignKeyConstraint(
            ["enrollment_id", "student_id"],
            ["app.enrollment.id", "app.enrollment.student_id"],
            name="fk_cancellation_student",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["student_id", "parent_id"],
            ["app.student_guardian.student_id", "app.student_guardian.parent_id"],
            name="fk_cancellation_guardian",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_cancellation_pending",
            "enrollment_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index("ix_cancellation_status", "status", "requested_at"),
        Index("ix_cancellation_parent", "parent_id", "requested_at"),
        Index("ix_cancellation_guardian", "student_id", "parent_id"),
        Index("ix_cancellation_enrollment", "enrollment_id"),
        CheckConstraint(
            "(status = 'pending') = (decided_at IS NULL)", name="ck_cancellation_decided"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    enrollment_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    parent_id: Mapped[uuid.UUID] = mapped_column(Uuid)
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

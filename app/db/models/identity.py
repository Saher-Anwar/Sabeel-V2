"""People, RBAC and guardianship (05 DBML, TableGroup ``identity``)."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CHAR,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    PrimaryKeyConstraint,
    String,
    Text,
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
from app.domain.enums import AppUserStatus, ProgramType, StudentGender


class AppUser(Base):
    __tablename__ = "app_user"
    __table_args__ = (
        Index("ix_app_user_created", "created_at", "id"),
        Index(
            "uq_app_user_phone",
            "phone_e164",
            unique=True,
            postgresql_where=text("phone_e164 IS NOT NULL"),
        ),
        CheckConstraint("email = lower(btrim(email))", name="ck_app_user_email_lower"),
        CheckConstraint("phone_e164 ~ '^\\+[1-9][0-9]{6,14}$'", name="ck_app_user_phone"),
        CheckConstraint(
            "(status = 'anonymised') = (anonymised_at IS NOT NULL)", name="ck_app_user_anonymised"
        ),
        CheckConstraint(
            "status = 'anonymised' OR email IS NOT NULL", name="ck_app_user_email_required"
        ),
        CheckConstraint("email_locale IN ('en','ar')", name="ck_app_user_email_locale"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    cognito_sub: Mapped[uuid.UUID | None] = mapped_column(Uuid, unique=True)
    email: Mapped[str | None] = mapped_column(String(320), unique=True)
    phone_e164: Mapped[str | None] = mapped_column(String(16))
    first_name: Mapped[str | None] = mapped_column(String(100))
    last_name: Mapped[str | None] = mapped_column(String(100))
    avatar_media_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.media_object.id", ondelete="SET NULL", use_alter=True)
    )
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    gender: Mapped[str | None] = mapped_column(String(32))
    occupation: Mapped[str | None] = mapped_column(String(100))
    address_line1: Mapped[str | None] = mapped_column(String(200))
    address_line2: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str | None] = mapped_column(String(100))
    province: Mapped[str | None] = mapped_column(CHAR(2))
    postal_code: Mapped[str | None] = mapped_column(String(10))
    country: Mapped[str | None] = mapped_column(CHAR(2))
    emergency_contact_name: Mapped[str | None] = mapped_column(String(200))
    emergency_contact_phone: Mapped[str | None] = mapped_column(String(16))
    email_locale: Mapped[str] = mapped_column(String(8), server_default="en")
    status: Mapped[AppUserStatus] = mapped_column(pg_enum(AppUserStatus), server_default="active")
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    anonymised_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class Role(Base):
    __tablename__ = "role"
    __table_args__ = (Index("uq_role_name", text("lower(name)"), unique=True),)

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(64))
    description: Mapped[str | None] = mapped_column(String(500))
    is_system: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class RolePermission(Base):
    __tablename__ = "role_permission"
    __table_args__ = (
        PrimaryKeyConstraint("role_id", "permission"),
        Index("ix_role_permission_permission", "permission"),
        CheckConstraint("permission ~ '^[a-z_]+(\\.[a-z_]+)?$'", name="ck_role_permission_format"),
    )

    role_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("app.role.id", ondelete="CASCADE"))
    permission: Mapped[str] = mapped_column(String(64))


class RoleProgramScope(Base):
    __tablename__ = "role_program_scope"
    __table_args__ = (PrimaryKeyConstraint("role_id", "program_type"),)

    role_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.role.id", ondelete="CASCADE", name="fk_role_program_scope_role")
    )
    program_type: Mapped[ProgramType] = mapped_column(pg_enum(ProgramType))


class RoleAssignment(Base):
    __tablename__ = "role_assignment"
    __table_args__ = (
        UniqueConstraint("app_user_id", "role_id", name="uq_role_assignment"),
        Index("ix_role_assignment_role", "role_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    app_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    role_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("app.role.id", ondelete="RESTRICT"))
    granted_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Parent(Base):
    __tablename__ = "parent"
    __table_args__ = (
        Index("ix_parent_spouse", "spouse_parent_id"),
        CheckConstraint("spouse_parent_id IS DISTINCT FROM id", name="ck_parent_not_own_spouse"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    app_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT"), unique=True
    )
    spouse_parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.parent.id", ondelete="SET NULL")
    )
    spouse_name: Mapped[str | None] = mapped_column(String(200))
    spouse_email: Mapped[str | None] = mapped_column(String(320))
    spouse_phone_e164: Mapped[str | None] = mapped_column(String(16))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class Student(Base):
    __tablename__ = "student"
    __table_args__ = (
        CheckConstraint(
            "anonymised_at IS NULL OR (date_of_birth IS NULL AND medical_notes IS NULL AND"
            " special_care_options IS NULL AND photo_media_id IS NULL)",
            name="ck_student_anonymised",
        ),
        CheckConstraint(
            "(medical_consent_at IS NULL) = (medical_consent_version IS NULL)",
            name="ck_student_medical_consent_pair",
        ),
        CheckConstraint(
            "(photo_consent_at IS NULL) = (photo_consent_version IS NULL)",
            name="ck_student_photo_consent_pair",
        ),
        CheckConstraint(
            "medical_notes IS NULL OR medical_consent_at IS NOT NULL",
            name="ck_student_medical_consent",
        ),
        CheckConstraint(
            "photo_media_id IS NULL OR photo_consent_at IS NOT NULL",
            name="ck_student_photo_consent",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    gender: Mapped[StudentGender | None] = mapped_column(pg_enum(StudentGender))
    medical_notes: Mapped[str | None] = mapped_column(Text)
    special_care_options: Mapped[str | None] = mapped_column(Text)
    preferred_language: Mapped[str | None] = mapped_column(String(35))
    photo_media_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.media_object.id", ondelete="SET NULL")
    )
    medical_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    medical_consent_version: Mapped[str | None] = mapped_column(String(16))
    photo_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    photo_consent_version: Mapped[str | None] = mapped_column(String(16))
    memorized_3_juz: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    anonymised_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class StudentGuardian(Base):
    __tablename__ = "student_guardian"
    __table_args__ = (
        PrimaryKeyConstraint("student_id", "parent_id"),
        Index("ix_student_guardian_parent", "parent_id"),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.student.id", ondelete="CASCADE")
    )
    parent_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.parent.id", ondelete="RESTRICT")
    )
    relationship: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = created_at()


class Teacher(Base):
    __tablename__ = "teacher"
    __table_args__ = (UniqueConstraint("app_user_id", name="uq_teacher_user"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    app_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    joined_on: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()

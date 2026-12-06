"""Community content (05 DBML, TableGroup ``content``)."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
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
from app.domain.enums import AnnouncementStatus, Audience, PollStatus


class Announcement(Base):
    __tablename__ = "announcement"
    __table_args__ = (
        Index("ix_announcement_visible", "status", "publish_at"),
        CheckConstraint(
            "status <> 'published' OR publish_at IS NOT NULL", name="ck_announcement_publish_at"
        ),
        CheckConstraint(
            "expires_at IS NULL OR publish_at IS NULL OR expires_at > publish_at",
            name="ck_announcement_expiry",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    audience: Mapped[Audience] = mapped_column(pg_enum(Audience))
    status: Mapped[AnnouncementStatus] = mapped_column(
        pg_enum(AnnouncementStatus), server_default="draft"
    )
    publish_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class ReferencePerson(Base):
    __tablename__ = "reference_person"

    id: Mapped[uuid.UUID] = uuid_pk()
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    title: Mapped[str | None] = mapped_column(String(200))
    photo_media_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.media_object.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class Poll(Base):
    __tablename__ = "poll"
    __table_args__ = (
        Index("ix_poll_list", "status", "audience", "created_at"),
        Index("ix_poll_due_open", "status", "opens_at"),
        Index("ix_poll_due_close", "status", "closes_at"),
        CheckConstraint(
            "closes_at IS NULL OR opens_at IS NULL OR closes_at > opens_at", name="ck_poll_window"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    audience: Mapped[Audience] = mapped_column(pg_enum(Audience))
    status: Mapped[PollStatus] = mapped_column(pg_enum(PollStatus), server_default="draft")
    opens_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closes_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    anonymous_voting: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)


class PollOption(Base):
    __tablename__ = "poll_option"
    __table_args__ = (
        UniqueConstraint("poll_id", "position", name="uq_poll_option_position"),
        UniqueConstraint("id", "poll_id", name="uq_poll_option_id_poll"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    poll_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("app.poll.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(SmallInteger)
    label: Mapped[str] = mapped_column(String(200))


class PollVote(Base):
    __tablename__ = "poll_vote"
    __table_args__ = (
        PrimaryKeyConstraint("poll_id", "app_user_id"),
        ForeignKeyConstraint(
            ["poll_option_id", "poll_id"],
            ["app.poll_option.id", "app.poll_option.poll_id"],
            name="fk_poll_vote_option",
            ondelete="CASCADE",
        ),
        Index("ix_poll_vote_user", "app_user_id", "voted_at"),
        Index("ix_poll_vote_option", "poll_option_id", "poll_id"),
    )

    poll_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("app.poll.id", ondelete="CASCADE"))
    app_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app.app_user.id", ondelete="RESTRICT")
    )
    poll_option_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    voted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RamadanConfig(Base):
    __tablename__ = "ramadan_config"
    __table_args__ = (
        CheckConstraint("end_date > start_date", name="ck_ramadan_dates"),
        CheckConstraint("hijri_year BETWEEN 1400 AND 1600", name="ck_ramadan_year"),
    )

    hijri_year: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    updated_at: Mapped[datetime] = updated_at()
    version: Mapped[int] = version_column()

    __mapper_args__ = versioned(version)

"""Declarative base, constraint naming and the column shapes every table repeats (05 §2).

All tables live in schema ``app``. Constraint names follow the ``pk_ uq_ ix_ ck_ fk_`` convention;
names given in the DBML are kept as they are.
"""

import re
import uuid
from datetime import datetime
from enum import StrEnum
from functools import cache
from typing import Any

from sqlalchemy import DateTime, Enum, FetchedValue, Integer, MetaData, Uuid, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, MappedColumn, mapped_column

SCHEMA = "app"
NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s",
    "ck": "%(constraint_name)s",
}


# Server-set values (the trigger's ``updated_at``, defaults) come back with RETURNING, so a row
# stays readable after its Unit of Work closes (``expire_on_commit=False``).
EAGER_DEFAULTS: dict[str, Any] = {"eager_defaults": True}


class Base(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA, naming_convention=NAMING_CONVENTION)
    __mapper_args__ = EAGER_DEFAULTS


def enum_type_name(enum: type[StrEnum]) -> str:
    """``AppUserStatus`` → ``app_user_status``."""
    return re.sub(r"(?<!^)(?=[A-Z])", "_", enum.__name__).lower()


@cache
def pg_enum(enum: type[StrEnum]) -> Enum:
    """One shared Postgres ENUM type per Python enum, storing the values."""
    return Enum(
        enum,
        name=enum_type_name(enum),
        schema=SCHEMA,
        metadata=Base.metadata,
        values_callable=lambda members: [m.value for m in members],
        validate_strings=True,
    )


def uuid_pk() -> MappedColumn[uuid.UUID]:
    """The app supplies a UUIDv7 before INSERT (06 B-14); ``uuidv7()`` is only the fallback."""
    return mapped_column(
        Uuid, primary_key=True, default=uuid.uuid7, server_default=text("uuidv7()")
    )


def created_at() -> MappedColumn[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


def updated_at() -> MappedColumn[datetime]:
    """Set by the ``touch_updated_at()`` trigger on UPDATE, so the ORM reads it back."""
    return mapped_column(
        DateTime(timezone=True), server_default=func.now(), server_onupdate=FetchedValue()
    )


def version_column() -> MappedColumn[int]:
    return mapped_column(Integer, server_default=text("0"))


def _next_version(current: int | None) -> int:
    return 0 if current is None else current + 1


def versioned(column: Mapped[int]) -> dict[str, Any]:
    """``__mapper_args__`` for the optimistic lock: a stale UPDATE raises (05 §6, 02 C-9a)."""
    return {**EAGER_DEFAULTS, "version_id_col": column, "version_id_generator": _next_version}

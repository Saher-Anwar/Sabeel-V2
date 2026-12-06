"""Session factory (06 §1)."""

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker


def session_factory(engine: Engine) -> sessionmaker[Session]:
    """Sessions for the Unit of Work. Rows stay readable after commit (a service returns them)."""
    return sessionmaker(engine, expire_on_commit=False)

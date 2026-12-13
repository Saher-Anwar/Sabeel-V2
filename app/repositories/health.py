"""The database check of ``GET /v1/health`` (02 §3.1): ``SELECT 1`` with a 500 ms timeout."""

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

PING_TIMEOUT = "500ms"


def ping(session: Session) -> bool:
    try:
        session.execute(text(f"SET LOCAL statement_timeout = '{PING_TIMEOUT}'"))
        return bool(session.execute(text("SELECT 1")).scalar_one() == 1)
    except DBAPIError:
        return False

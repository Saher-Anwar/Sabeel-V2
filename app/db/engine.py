"""The SQLAlchemy engine: one connection per Lambda environment, a fresh password per connect.

Design: 06 §2.5, 05 §7 "Connections", 01 A-9. Pool of 1 with no overflow and a short
``pool_timeout``, so a second checkout in one request fails fast (B-R3). ``password`` is called on
every new connection: with IAM auth it returns a fresh token (tokens are checked only at connect);
the boto3 call lives in an adapter, because ``app.db`` may not import boto3 (06 §2.1).
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import URL

POOL_SIZE = 1
MAX_OVERFLOW = 0
POOL_TIMEOUT_SECONDS = 1.0
POOL_RECYCLE_SECONDS = 600
CONNECT_TIMEOUT_SECONDS = 5

RDS_CA_BUNDLE = Path(__file__).resolve().parent / "certs" / "rds-us-east-1-bundle.pem"
"""The us-east-1 RDS root CAs, packaged in the zip (06 §2.5, NFR-22: one Region)."""

SslMode = Literal["disable", "prefer", "require", "verify-full"]
PasswordProvider = Callable[[], str]


@dataclass(frozen=True)
class DbTarget:
    """Where to connect and as whom. ``user`` is the role of the entrypoint (01 A-6)."""

    host: str
    port: int
    database: str
    user: str
    sslmode: SslMode = "verify-full"
    sslrootcert: Path | None = None
    application_name: str = "sabeel"

    def __post_init__(self) -> None:
        if self.sslmode == "verify-full" and self.sslrootcert is None:
            raise ValueError("sslmode=verify-full needs sslrootcert")


def connect_args(target: DbTarget) -> dict[str, Any]:
    """libpq parameters other than host, port, database, user and password."""
    args: dict[str, Any] = {
        "sslmode": target.sslmode,
        "application_name": target.application_name,
        "connect_timeout": CONNECT_TIMEOUT_SECONDS,
    }
    if target.sslrootcert is not None:
        args["sslrootcert"] = str(target.sslrootcert)
    return args


def build_engine(target: DbTarget, password: PasswordProvider) -> Engine:
    """Create the engine. No connection is opened here (SnapStart snapshots the app at init)."""
    url = URL.create(
        "postgresql+psycopg",
        username=target.user,
        host=target.host,
        port=target.port,
        database=target.database,
    )
    engine = create_engine(
        url,
        pool_size=POOL_SIZE,
        max_overflow=MAX_OVERFLOW,
        pool_timeout=POOL_TIMEOUT_SECONDS,
        pool_recycle=POOL_RECYCLE_SECONDS,
        pool_pre_ping=True,
        connect_args=connect_args(target),
    )

    @event.listens_for(engine, "do_connect")
    def _fresh_password(
        _dialect: object, _record: object, _args: object, params: dict[str, Any]
    ) -> None:
        params["password"] = password()

    return engine

"""Database settings, the IAM token adapter and the engine wiring (06 §2.5, 01 A-6)."""

import uuid
from collections.abc import Callable
from typing import cast
from urllib.parse import parse_qs, urlsplit

import pytest
from app.adapters.aws.rds_auth import RdsIamToken
from app.bootstrap import DatabaseNotConfiguredError, database_engine, database_target
from app.db.engine import RDS_CA_BUNDLE, DbTarget, connect_args
from app.db.models.base import Base
from app.db.uow import NestedTransactionError, UnitOfWork, sqlstate
from app.domain.enums import AttemptStatus
from app.domain.transaction import mark_transaction_open
from app.repositories.transitions import transition
from app.settings import DbAuth, Environment, NotificationsMode, Settings
from pydantic import SecretStr, ValidationError
from sqlalchemy import literal, select
from sqlalchemy.orm import Session, sessionmaker

SetEnv = Callable[..., None]


def settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "environment": Environment.STAGING,
        "notifications_mode": NotificationsMode.OFF,
        "db_host": "db.example.internal",
        "db_user": "app_api",
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


# --- settings ---------------------------------------------------------------------------------


def test_iam_auth_is_the_default_and_targets_verify_full_with_the_packaged_ca() -> None:
    target = database_target(settings())
    assert target.sslmode == "verify-full"
    assert target.sslrootcert == RDS_CA_BUNDLE
    assert RDS_CA_BUNDLE.read_text().count("BEGIN CERTIFICATE") == 3  # RSA2048, RSA4096, ECC384
    assert (target.host, target.port, target.database, target.user) == (
        "db.example.internal",
        5432,
        "sabeel",
        "app_api",
    )
    assert connect_args(target)["sslrootcert"] == str(RDS_CA_BUNDLE)


def test_a_database_password_is_refused_with_iam_auth() -> None:
    with pytest.raises(ValidationError, match="db_password"):
        settings(db_password=SecretStr("x"))


def test_a_database_password_is_refused_outside_local_and_ci() -> None:
    with pytest.raises(ValidationError, match="db_auth=password"):
        settings(db_auth=DbAuth.PASSWORD, db_password=SecretStr("x"))


def test_password_auth_in_ci_uses_the_given_password_without_tls_verification() -> None:
    config = settings(
        environment=Environment.CI, db_auth=DbAuth.PASSWORD, db_password=SecretStr("pw")
    )
    target = database_target(config)
    assert target.sslmode == "prefer"
    assert target.sslrootcert is None
    assert "pw" not in repr(config)  # SecretStr never prints


def test_password_auth_needs_a_password() -> None:
    config = settings(environment=Environment.LOCAL, db_auth=DbAuth.PASSWORD)
    with pytest.raises(DatabaseNotConfiguredError, match="SABEEL_DB_PASSWORD"):
        database_engine(config)


@pytest.mark.parametrize("missing", ["db_host", "db_user"])
def test_host_and_user_are_required_to_build_an_engine(missing: str) -> None:
    with pytest.raises(DatabaseNotConfiguredError, match=f"SABEEL_{missing.upper()}"):
        database_target(settings(**{missing: None}))


def test_engine_from_settings_opens_no_connection_and_uses_a_pool_of_one() -> None:
    engine = database_engine(
        settings(environment=Environment.CI, db_auth=DbAuth.PASSWORD, db_password=SecretStr("p"))
    )
    try:
        assert engine.pool.size() == 1  # type: ignore[attr-defined]
        assert engine.pool.checkedout() == 0  # type: ignore[attr-defined]
        assert engine.url.username == "app_api"
        assert engine.url.password is None  # the password is added per connect, never in the URL
    finally:
        engine.dispose()


def test_iam_engine_gets_its_password_from_the_token_adapter(environ: SetEnv) -> None:
    fake_aws(environ)
    engine = database_engine(settings())
    try:
        assert engine.url.password is None
    finally:
        engine.dispose()


# --- the IAM token adapter -------------------------------------------------------------------


def fake_aws(environ: SetEnv) -> None:
    """Static fake credentials: presigning is local, so no request leaves the process."""
    environ(
        AWS_ACCESS_KEY_ID="testing",
        AWS_SECRET_ACCESS_KEY="testing",
        AWS_CONFIG_FILE="/dev/null",
        AWS_SHARED_CREDENTIALS_FILE="/dev/null",
        AWS_EC2_METADATA_DISABLED="true",
    )


def test_iam_token_is_a_presigned_connect_request_for_the_role(environ: SetEnv) -> None:
    fake_aws(environ)
    provider = RdsIamToken(
        host="db.example.internal", port=5432, user="app_worker", region="us-east-1"
    )
    token = provider()
    parts = urlsplit(f"https://{token}")
    query = parse_qs(parts.query)
    assert parts.netloc == "db.example.internal:5432"
    assert query["Action"] == ["connect"]
    assert query["DBUser"] == ["app_worker"]
    assert query["X-Amz-Credential"][0].endswith("/us-east-1/rds-db/aws4_request")
    assert "X-Amz-Signature" in query


def test_verify_full_needs_the_ca_bundle() -> None:
    with pytest.raises(ValueError, match="sslrootcert"):
        DbTarget("db.example.internal", 5432, "sabeel", "app_api", sslmode="verify-full")


def test_sqlstate_of_a_non_database_error_is_none() -> None:
    assert sqlstate(RuntimeError("not from the driver")) is None


def test_a_read_inside_a_transaction_fails_at_once() -> None:
    uow = UnitOfWork(sessionmaker())
    with mark_transaction_open(), pytest.raises(NestedTransactionError), uow.read():
        pass


def test_transition_needs_a_model_mapped_to_one_table() -> None:
    joined = type("Joined", (), {"__table__": select(literal(1)).subquery()})
    with pytest.raises(TypeError, match="one table"):
        transition(
            cast(Session, None), cast(type[Base], joined), uuid.uuid4(),
            expected=AttemptStatus.SUCCEEDED, new=AttemptStatus.FAILED,
        )  # fmt: skip

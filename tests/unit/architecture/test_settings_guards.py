"""T-ARC-04: settings guards (ADR-14, 06 §2.5)."""

from collections.abc import Callable

import pytest
from app.settings import (
    DbAuth,
    Environment,
    NotificationsMode,
    SecretInEnvironmentError,
    Settings,
    UnknownSettingError,
    reject_secret_shaped_values,
)
from pydantic import ValidationError

SetEnv = Callable[..., None]


def secret_like(prefix: str) -> str:
    """A value shaped like a Stripe secret, built at run time so no scanner sees a literal key."""
    return f"{prefix}_" + "aB3dE5fG7hJ9kL1m"


SECRET_SHAPES = [
    pytest.param(secret_like("sk_" + "live"), id="secret-key"),
    pytest.param(secret_like("sk_" + "test"), id="test-secret-key"),
    pytest.param(secret_like("rk_" + "live"), id="restricted-key"),
    pytest.param(secret_like("sk_" + "org"), id="org-key"),
    pytest.param(secret_like("whsec"), id="webhook-secret"),
    pytest.param("Authorization: Bearer " + secret_like("rk_" + "test"), id="embedded"),
]


@pytest.mark.tid("T-ARC-04")
@pytest.mark.parametrize("environment", ["staging", "prod", "dev"])
def test_t_arc_04_password_auth_is_refused_outside_local_and_ci(
    environ: SetEnv, environment: str
) -> None:
    environ(
        SABEEL_ENVIRONMENT=environment,
        SABEEL_NOTIFICATIONS_MODE="log",
        SABEEL_DB_AUTH="password",
    )
    with pytest.raises(ValidationError, match="db_auth=password is refused"):
        Settings.load()


@pytest.mark.tid("T-ARC-04")
@pytest.mark.parametrize("environment", ["local", "ci"])
def test_t_arc_04_password_auth_is_allowed_locally_and_in_ci(
    environ: SetEnv, environment: str
) -> None:
    environ(
        SABEEL_ENVIRONMENT=environment,
        SABEEL_NOTIFICATIONS_MODE="off",
        SABEEL_DB_AUTH="password",
    )
    assert Settings.load().db_auth is DbAuth.PASSWORD


@pytest.mark.tid("T-ARC-04")
@pytest.mark.parametrize("environment", ["dev", "staging", "prod"])
def test_t_arc_04_deployed_environments_default_to_iam(environ: SetEnv, environment: str) -> None:
    environ(SABEEL_ENVIRONMENT=environment, SABEEL_NOTIFICATIONS_MODE="log")
    assert Settings.load().db_auth is DbAuth.IAM


@pytest.mark.tid("T-ARC-04")
@pytest.mark.parametrize("value", SECRET_SHAPES)
def test_t_arc_04_secret_shaped_env_value_aborts_startup(environ: SetEnv, value: str) -> None:
    environ(
        SABEEL_ENVIRONMENT="ci",
        SABEEL_NOTIFICATIONS_MODE="off",
        UNRELATED_VARIABLE=value,
    )
    with pytest.raises(SecretInEnvironmentError) as raised:
        Settings.load()
    assert raised.value.names == ["UNRELATED_VARIABLE"]
    assert "aB3dE5fG7hJ9kL1m" not in str(raised.value), "the value must never be echoed"


@pytest.mark.tid("T-ARC-04")
def test_t_arc_04_guard_names_every_offender_sorted() -> None:
    with pytest.raises(SecretInEnvironmentError) as raised:
        reject_secret_shaped_values(
            {"B": secret_like("sk_" + "live"), "A": secret_like("whsec"), "C": "fine"}
        )
    assert raised.value.names == ["A", "B"]


@pytest.mark.parametrize(
    "value",
    ["pk_" + "live_aB3dE5fG7hJ9kL1m", "task_ready_for_review", "sk_", "risk_assessment", ""],
)
def test_guard_ignores_values_that_are_not_stripe_secrets(value: str) -> None:
    reject_secret_shaped_values({"VARIABLE": value})


def test_environment_is_required_so_a_bad_deploy_fails_at_cold_start(environ: SetEnv) -> None:
    environ(SABEEL_NOTIFICATIONS_MODE="off")
    with pytest.raises(ValidationError, match="environment"):
        Settings.load()


def test_notifications_mode_is_required(environ: SetEnv) -> None:
    environ(SABEEL_ENVIRONMENT="local")
    with pytest.raises(ValidationError, match="notifications_mode"):
        Settings.load()


def test_a_misspelled_setting_is_an_error_not_a_silent_default(environ: SetEnv) -> None:
    environ(
        SABEEL_ENVIRONMENT="local",
        SABEEL_NOTIFICATIONS_MODE="off",
        SABEEL_DB_AUHT="password",
    )
    with pytest.raises(UnknownSettingError, match="SABEEL_DB_AUHT"):
        Settings.load()


def test_settings_are_frozen(environ: SetEnv) -> None:
    environ(SABEEL_ENVIRONMENT="local", SABEEL_NOTIFICATIONS_MODE="off")
    settings = Settings.load()
    with pytest.raises(ValidationError, match="frozen"):
        settings.environment = Environment.PROD  # type: ignore[misc]


@pytest.mark.parametrize(
    ("environment", "livemode", "key_mode"),
    [
        ("local", False, "test"),
        ("ci", False, "test"),
        ("dev", False, "test"),
        ("staging", False, "test"),
        ("prod", True, "live"),
    ],
)
def test_only_prod_is_livemode(
    environ: SetEnv, environment: str, livemode: bool, key_mode: str
) -> None:
    environ(SABEEL_ENVIRONMENT=environment, SABEEL_NOTIFICATIONS_MODE="log")
    settings = Settings.load()
    assert settings.livemode is livemode
    assert settings.stripe_key_mode == key_mode


def test_region_is_us_east_1_only(environ: SetEnv) -> None:
    environ(
        SABEEL_ENVIRONMENT="local", SABEEL_NOTIFICATIONS_MODE="off", SABEEL_REGION="ca-central-1"
    )
    with pytest.raises(ValidationError, match="region"):
        Settings.load()


def test_queue_map_is_read_from_json(environ: SetEnv) -> None:
    environ(
        SABEEL_ENVIRONMENT="local",
        SABEEL_NOTIFICATIONS_MODE=NotificationsMode.LOG.value,
        SABEEL_QUEUES='{"outbox.fifo": "https://sqs.example/outbox.fifo"}',
    )
    assert dict(Settings.load().queues) == {"outbox.fifo": "https://sqs.example/outbox.fifo"}

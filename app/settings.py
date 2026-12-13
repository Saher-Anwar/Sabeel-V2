"""Settings: a frozen pydantic-settings object, validated at import (06 §2.5, B-8).

The object holds names, ARNs and switches only, never a secret value (ADR-14). Two guards back that
rule: an environment value shaped like a Stripe key aborts startup, and password database
authentication is refused everywhere except ``local`` and ``ci`` (T-ARC-04).
"""

import os
import re
from collections.abc import Mapping
from enum import StrEnum
from functools import lru_cache
from typing import Literal, Self

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_PREFIX = "SABEEL_"

# Stripe secret keys (``sk_``, ``rk_``, org keys) and webhook signing secrets (``whsec_``).
# Publishable keys (``pk_``) are public data (ADR-06 d) and are not matched.
SECRET_SHAPE = re.compile(r"(?<![A-Za-z0-9])(?:(?:sk|rk)_[A-Za-z0-9_]{8,}|whsec_[A-Za-z0-9]{8,})")


class Environment(StrEnum):
    """Where the code runs. ``dev`` is an on-demand stack in the dev account (CR-3)."""

    LOCAL = "local"
    CI = "ci"
    DEV = "dev"
    STAGING = "staging"
    PROD = "prod"


class DbAuth(StrEnum):
    """How the application authenticates to PostgreSQL."""

    IAM = "iam"
    PASSWORD = "password"  # noqa: S105  (a mode name, not a password)


class NotificationsMode(StrEnum):
    """04 N-10: ``off`` sends nothing, ``log`` only logs, ``live`` sends through SES."""

    OFF = "off"
    LOG = "log"
    LIVE = "live"


class SecretInEnvironmentError(RuntimeError):
    """An environment value looks like a Stripe key or a webhook secret (ADR-14, NFR-18)."""

    def __init__(self, names: list[str]) -> None:
        self.names = names
        # Names only: the value must never reach a log or a traceback.
        super().__init__(
            "environment values shaped like Stripe secrets are refused (ADR-14); "
            f"remove them from: {', '.join(names)}"
        )


class UnknownSettingError(ValueError):
    """A ``SABEEL_*`` variable names no setting: a typo that would silently use a default."""

    def __init__(self, names: list[str]) -> None:
        self.names = names
        super().__init__(f"unknown settings in the environment: {', '.join(names)}")


def reject_secret_shaped_values(environ: Mapping[str, str]) -> None:
    """Raise :class:`SecretInEnvironmentError` if a value matches ``sk_``, ``rk_`` or ``whsec_``."""
    offenders = sorted(name for name, value in environ.items() if SECRET_SHAPE.search(value))
    if offenders:
        raise SecretInEnvironmentError(offenders)


# Password authentication exists only for the Docker Compose stack and the CI runner.
_PASSWORD_AUTH_ENVIRONMENTS = frozenset({Environment.LOCAL, Environment.CI})


class Settings(BaseSettings):
    """Plain configuration read once from ``SABEEL_*`` environment variables."""

    model_config = SettingsConfigDict(env_prefix=ENV_PREFIX, frozen=True, extra="forbid")

    environment: Environment
    """No default: a deploy that forgets it fails at cold start."""

    notifications_mode: NotificationsMode
    """No default, for the same reason: no environment may email people by accident."""

    region: Literal["us-east-1"] = "us-east-1"
    """NFR-22: one Region only."""

    db_auth: DbAuth = DbAuth.IAM
    """IAM unless the environment is explicitly ``local`` or ``ci``."""

    queues: Mapping[str, str] = {}
    """Queue name -> URL, JSON from Terraform (``SABEEL_QUEUES``, 01 §4)."""

    db_host: str | None = None
    """RDS endpoint (Terraform output). Required to build an engine; not every test needs one."""

    db_port: int = 5432

    db_name: str = "sabeel"

    db_user: str | None = None
    """Postgres role of the entrypoint: app_api, app_worker, app_jobs or app_migrator (01 A-6)."""

    db_master_secret_arn: str | None = None
    """``migrate`` only: the RDS-managed master secret, read on each run (CR-6 §2.1). Unset where
    an administrator prepares the roles instead (local, CI: ``scripts/db_setup.py``)."""

    db_password: SecretStr | None = None
    """Only with ``db_auth=password``, so only in ``local`` and ``ci`` (Compose and test DBs)."""

    @model_validator(mode="after")
    def _password_auth_only_where_allowed(self) -> Self:
        if self.db_auth is DbAuth.PASSWORD and self.environment not in _PASSWORD_AUTH_ENVIRONMENTS:
            raise ValueError(
                f"db_auth=password is refused when environment={self.environment.value}"
            )
        if self.db_password is not None and self.db_auth is not DbAuth.PASSWORD:
            raise ValueError("db_password is allowed only with db_auth=password (local, ci)")
        return self

    @property
    def livemode(self) -> bool:
        """True only in prod: the one environment that talks to live Stripe."""
        return self.environment is Environment.PROD

    @property
    def stripe_key_mode(self) -> Literal["live", "test"]:
        """The mode the Stripe org key must have (03 §3.4: mode match on account registration)."""
        return "live" if self.livemode else "test"

    @classmethod
    def load(cls) -> Self:
        """Check the environment for secrets and typos, then read the settings."""
        reject_secret_shaped_values(os.environ)
        known = {f"{ENV_PREFIX}{name}".upper() for name in cls.model_fields}
        unknown = sorted(
            name
            for name in os.environ
            if name.upper().startswith(ENV_PREFIX) and name.upper() not in known
        )
        if unknown:
            raise UnknownSettingError(unknown)
        return cls()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """The process-wide settings; entrypoints call it at import so a bad deploy fails early."""
    return Settings.load()

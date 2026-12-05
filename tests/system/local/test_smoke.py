"""System-level smoke test: the local compose stack is defined as designed (06 §4).

The full Sys-L suite (compose up + CI org sandbox) starts with M7. This check reads the stack
definition through ``docker compose config`` and needs only the Docker CLI.
"""

import json
import os
import shutil
import subprocess

import pytest

from tests.oracles.catalogue import REPO_ROOT

pytestmark = pytest.mark.skipif(shutil.which("docker") is None, reason="needs the Docker CLI")


def compose_config() -> dict[str, dict[str, object]]:
    out = subprocess.run(
        [
            "docker",
            "compose",
            "-f",
            str(REPO_ROOT / "docker-compose.yml"),
            "config",
            "--no-interpolate",  # never resolve values from .env: they may be a sandbox key
            "--format",
            "json",
        ],
        capture_output=True,
        text=True,
        check=True,
        env={
            "PATH": os.environ.get("PATH", ""),
            "HOME": os.environ.get("HOME", ""),
            "COMPOSE_PROFILES": "stripe-cli,aws",
        },
    )
    services: dict[str, dict[str, object]] = json.loads(out.stdout)["services"]
    return services


def test_compose_defines_the_designed_services() -> None:
    services = compose_config()
    assert set(services) == {"postgres", "api", "worker", "stripe-cli", "moto"}
    assert services["postgres"]["image"] == "postgres:18"
    assert services["stripe-cli"]["profiles"] == ["stripe-cli"]
    assert services["moto"]["profiles"] == ["aws"]


def test_only_the_stripe_cli_service_receives_a_stripe_key() -> None:
    """ADR-14: the app never sees a Stripe key in its environment."""
    for name, service in compose_config().items():
        environment = service.get("environment", {})
        assert isinstance(environment, dict)
        has_key = any("STRIPE" in variable for variable in environment)
        assert has_key == (name == "stripe-cli"), name

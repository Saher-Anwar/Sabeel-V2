"""The rest of the test tooling runs on Python 3.14 (07 T-R4, 06 B-R4): one real use of each."""

import subprocess
import sys
import time
from datetime import UTC, datetime
from importlib.metadata import entry_points

import time_machine
from faker import Faker
from syrupy.assertion import SnapshotAssertion


def test_time_machine_moves_the_clock() -> None:
    target = datetime(2030, 6, 1, 12, 0, tzinfo=UTC)
    with time_machine.travel(target, tick=False):
        assert time.time() == target.timestamp()
    assert time.time() != target.timestamp()


def test_faker_is_seedable_and_synthetic() -> None:
    first = Faker("en_CA")
    first.seed_instance(7)
    second = Faker("en_CA")
    second.seed_instance(7)
    assert first.name() == second.name()


def test_syrupy_snapshot(snapshot: SnapshotAssertion) -> None:
    assert snapshot == {"template": "receipt", "locales": ["en", "ar"]}


def test_mutmut_runs() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "mutmut", "--help"], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    assert "run" in result.stdout


def test_pytest_plugins_are_installed_for_this_interpreter() -> None:
    found = {entry.name for entry in entry_points(group="pytest11")}
    assert {"randomly", "xdist", "asyncio", "pytest_cov", "syrupy"} <= found

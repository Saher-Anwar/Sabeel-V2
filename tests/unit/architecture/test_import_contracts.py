"""T-ARC-01: the import-linter contracts of 06 §2.1 hold and fail on a violation (M0 acceptance)."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.oracles.catalogue import REPO_ROOT

LINT_IMPORTS = [
    sys.executable,
    "-c",
    "import sys; from importlinter.cli import lint_imports_command as c; sys.exit(c())",
]


def run_lint_imports(cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(LINT_IMPORTS, cwd=cwd, capture_output=True, text=True, check=False)


@pytest.mark.tid("T-ARC-01")
def test_t_arc_01_contracts_hold() -> None:
    result = run_lint_imports(REPO_ROOT)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "0 broken" in result.stdout


VIOLATIONS = [
    pytest.param(
        "app/domain/bad.py",
        "import sqlalchemy\n",
        "domain is pure",
        id="domain-imports-sqlalchemy",
    ),
    pytest.param(
        "app/domain/bad.py",
        "from app.services import payments\n",
        "domain is pure",
        id="domain-imports-services",
    ),
    pytest.param(
        "app/services/bad.py",
        "from app.api import router\n",
        "layers: entrypoints",
        id="services-import-api-upward",
    ),
    pytest.param(
        "app/services/bad.py",
        "import boto3\n",
        "services: external systems only through ports",
        id="services-import-boto3",
    ),
    pytest.param(
        "app/api/bad.py",
        "import stripe\n",
        "stripe is importable only in app.adapters.stripe",
        id="api-imports-stripe",
    ),
    pytest.param(
        "app/api/bad.py",
        "from app.repositories import anything\n",
        "api and workers: through services",
        id="api-skips-services",
    ),
    pytest.param(
        "app/adapters/bad.py",
        "from app.services import payments\n",
        "adapters: ports only",
        id="adapter-imports-services",
    ),
    pytest.param(
        "app/entrypoints/auth_triggers.py",
        "import sqlalchemy\n",
        "auth_triggers: boto3 and the standard library only",
        id="auth-triggers-import-sqlalchemy",
    ),
]


@pytest.mark.tid("T-ARC-01")
@pytest.mark.parametrize(("path", "source", "contract"), VIOLATIONS)
def test_t_arc_01_contract_fails_on_a_deliberate_violation(
    tmp_path: Path, path: str, source: str, contract: str
) -> None:
    shutil.copytree(
        REPO_ROOT / "app", tmp_path / "app", ignore=shutil.ignore_patterns("__pycache__")
    )
    shutil.copy(REPO_ROOT / "pyproject.toml", tmp_path / "pyproject.toml")
    target = tmp_path / path
    target.write_text(target.read_text() + source if target.exists() else source)

    result = run_lint_imports(tmp_path)

    assert result.returncode != 0, "the violation went unnoticed"
    broken = result.stdout.split("Broken contracts")[-1]
    assert contract in broken, result.stdout

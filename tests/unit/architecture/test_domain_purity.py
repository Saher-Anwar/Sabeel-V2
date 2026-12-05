"""T-ARC-01 (part): ``app.domain`` imports the standard library and itself, nothing else (06 §2.1).

The import-linter contract lists the packages that are forbidden. A list never covers the next
dependency somebody adds, so this test states the rule the other way round: an allow-list.
"""

import ast
import sys

import pytest

from tests.oracles.catalogue import REPO_ROOT

DOMAIN = REPO_ROOT / "app" / "domain"
ALLOWED_TOP_LEVEL = frozenset(sys.stdlib_module_names)


def _imports(source: str) -> list[tuple[str, int]]:
    """Return (absolute module name, relative level) of every import statement in ``source``."""
    found: list[tuple[str, int]] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.extend((alias.name, 0) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            found.append((node.module or "", node.level))
    return found


def _violations(source: str) -> list[str]:
    bad: list[str] = []
    for module, level in _imports(source):
        if level:  # relative imports stay inside the package they are written in
            continue
        if module == "app.domain" or module.startswith("app.domain."):
            continue
        if module.split(".")[0] not in ALLOWED_TOP_LEVEL:
            bad.append(module)
    return bad


@pytest.mark.tid("T-ARC-01")
def test_t_arc_01_domain_imports_only_the_standard_library_and_itself() -> None:
    files = sorted(DOMAIN.rglob("*.py"))
    assert files, "app/domain has no modules: the path moved"
    offences = {
        str(path.relative_to(REPO_ROOT)): bad
        for path in files
        if (bad := _violations(path.read_text()))
    }
    assert offences == {}


@pytest.mark.tid("T-ARC-01")
@pytest.mark.parametrize(
    "source",
    [
        "import requests",
        "from attrs import define",
        "from app.services import payments",
        "import app.repositories.x",
        "from pydantic import BaseModel",
    ],
)
def test_t_arc_01_the_domain_check_catches_a_foreign_import(source: str) -> None:
    """The check itself is tested: each line is a deliberate violation (07 T-4)."""
    assert _violations(source) != []


@pytest.mark.tid("T-ARC-01")
@pytest.mark.parametrize(
    "source",
    [
        "import decimal",
        "from datetime import date",
        "from app.domain.money import Money",
        "from . import x",
    ],
)
def test_t_arc_01_the_domain_check_allows_stdlib_and_itself(source: str) -> None:
    assert _violations(source) == []

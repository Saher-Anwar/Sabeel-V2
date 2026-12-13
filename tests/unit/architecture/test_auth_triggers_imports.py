"""T-ARC-03 (part): ``auth_triggers`` imports only ``boto3`` and the standard library (06 §2.1)."""

import ast
import json
import subprocess
import sys

import pytest

from tests.oracles.catalogue import REPO_ROOT

MODULE = "app.entrypoints.auth_triggers"
SOURCE = REPO_ROOT / "app" / "entrypoints" / "auth_triggers.py"
ALLOWED_TOP_LEVEL = frozenset(sys.stdlib_module_names) | {"boto3", "botocore"}


def imported_top_levels(source: str) -> set[str]:
    tops: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            tops.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "relative import in auth_triggers"
            tops.add((node.module or "").split(".")[0])
    return tops


@pytest.mark.tid("T-ARC-03")
def test_t_arc_03_auth_triggers_source_imports_only_boto3_and_stdlib() -> None:
    assert imported_top_levels(SOURCE.read_text()) <= ALLOWED_TOP_LEVEL


def _loaded_modules(statement: str) -> set[str]:
    code = f"import sys, json; {statement}; print(json.dumps(sorted(sys.modules)))"
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    )
    return set(json.loads(out.stdout))


@pytest.mark.tid("T-ARC-03")
def test_t_arc_03_importing_auth_triggers_loads_nothing_else() -> None:
    """At run time too: importing the handler must not pull in FastAPI, pydantic or the DB.

    What ``import boto3`` loads itself (urllib3, jmespath, ...) is part of the allowed baseline.
    """
    baseline = _loaded_modules("import boto3")
    loaded = _loaded_modules(f"import {MODULE}") - baseline
    third_party = {m.split(".")[0] for m in loaded} - ALLOWED_TOP_LEVEL - {"app"}
    assert third_party == set()
    assert {m for m in loaded if m.startswith("app.")} == {
        "app.entrypoints",
        MODULE,
    }, "auth_triggers must not import any other app module"


def test_detector_finds_a_forbidden_import() -> None:
    assert imported_top_levels("import json\nfrom fastapi import FastAPI\n") == {"json", "fastapi"}

"""Render a Terraform root's plan as JSON without touching its real backend.

Used by the INF checks T-TF-07 (`tf_boundary_check.py`) and T-NFR-10 (`tf_region_check.py`). The
whole `infra/` tree is copied to a temporary directory and the root gets a local-backend override,
so the plan needs AWS read access for data sources only, never the state bucket, and writes nothing
to AWS.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
INFRA = REPO / "infra"

_LOCAL_BACKEND = 'terraform {\n  backend "local" {}\n}\n'


def _run(args: list[str], cwd: Path) -> str:
    # Fixed terraform argument lists built in this module; no shell, no outside input.
    done = subprocess.run(args, cwd=cwd, check=False, capture_output=True, text=True)  # noqa: S603
    if done.returncode != 0:
        raise RuntimeError(f"{' '.join(args)} failed in {cwd}:\n{done.stderr or done.stdout}")
    return done.stdout


def render_plan(
    root: str, variables: dict[str, str], overrides: dict[str, str] | None = None
) -> dict[str, Any]:
    """Plan infra/<root> with the given -var values and extra override files (name -> HCL) in the
    temporary copy; return `terraform show -json` of the plan."""
    with tempfile.TemporaryDirectory(prefix="sabeel-tfplan-") as tmp:
        copy = Path(tmp) / "infra"
        shutil.copytree(INFRA, copy, ignore=shutil.ignore_patterns(".terraform", "*.tfstate*"))
        workdir = copy / root
        (workdir / "zz_local_backend_override.tf").write_text(_LOCAL_BACKEND)
        for name, hcl in (overrides or {}).items():
            (workdir / name).write_text(hcl)
        _run(["terraform", "init", "-input=false", "-no-color"], workdir)
        var_args = [f"-var={k}={v}" for k, v in sorted(variables.items())]
        _run(
            [
                "terraform",
                "plan",
                "-input=false",
                "-no-color",
                "-lock=false",
                "-out=plan.bin",
                *var_args,
            ],
            workdir,
        )
        shown: dict[str, Any] = json.loads(
            _run(["terraform", "show", "-json", "plan.bin"], workdir)
        )
        return shown


def planned_resources(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Every resource in planned_values, child modules included."""
    found: list[dict[str, Any]] = []

    def walk(module: dict[str, Any]) -> None:
        found.extend(module.get("resources", []))
        for child in module.get("child_modules", []):
            walk(child)

    walk(plan.get("planned_values", {}).get("root_module", {}))
    return found

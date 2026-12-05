"""T-ARC-03 (part): the import-time budget of the ``api`` handler (06 §5, REQ-2). Placeholder.

The harness is real: it runs ``python -X importtime`` on the handler and reads the cumulative time.
The budget is not: REQ-2 has no number yet, so the limit below only catches a catastrophe (a heavy
import added by accident). M3 sets the real budget from a measured baseline.
"""

import os
import subprocess
import sys

import pytest

from tests.oracles.catalogue import REPO_ROOT

HANDLER_MODULE = "app.entrypoints.api"
PLACEHOLDER_BUDGET_MS = 3000


def cumulative_ms(importtime_stderr: str, module: str) -> float:
    """Cumulative import time of ``module`` from ``-X importtime`` output, in milliseconds."""
    for line in importtime_stderr.splitlines():
        if line.startswith("import time:") and line.rstrip().endswith(f"| {module}"):
            cumulative_us = line.split("|")[1].strip()
            return int(cumulative_us) / 1000
    raise AssertionError(f"{module} not found in the -X importtime output")


def test_parser_reads_a_cumulative_figure() -> None:
    sample = (
        "import time: self [us] | cumulative | imported package\n"
        "import time:       120 |        340 | app.settings\n"
        "import time:       200 |       4200 | app.entrypoints.api\n"
    )
    assert cumulative_ms(sample, "app.entrypoints.api") == pytest.approx(4.2)


@pytest.mark.tid("T-ARC-03")
def test_t_arc_03_api_handler_import_time_is_within_the_placeholder_budget() -> None:
    # Not os.environ: a developer shell may hold values the settings guard refuses (ADR-14).
    env = {
        "PATH": os.environ.get("PATH", ""),
        "SABEEL_ENVIRONMENT": "ci",
        "SABEEL_NOTIFICATIONS_MODE": "off",
    }
    result = subprocess.run(
        [sys.executable, "-X", "importtime", "-c", f"import {HANDLER_MODULE}"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert cumulative_ms(result.stderr, HANDLER_MODULE) < PLACEHOLDER_BUDGET_MS

"""Generates ``openapi.json`` from the app (02 C-15, 06 §1).

``python -m scripts.export_openapi`` rewrites the file; ``--check`` fails when the committed file
differs from the generated one (the CI diff). The spec does not depend on the environment, so the
script builds the app with fixed ``ci`` settings and needs no environment variables.
"""

import json
import sys
from pathlib import Path
from typing import Any

from app.main import create_app
from app.settings import Environment, NotificationsMode, Settings

OPENAPI_PATH = Path(__file__).resolve().parent.parent / "openapi.json"


def build_spec() -> dict[str, Any]:
    """The OpenAPI document of the app, as plain JSON data."""
    settings = Settings(environment=Environment.CI, notifications_mode=NotificationsMode.OFF)
    spec: dict[str, Any] = create_app(settings).openapi()
    return spec


def render(spec: dict[str, Any]) -> str:
    """Stable text form: sorted keys, two-space indent, one trailing newline."""
    return json.dumps(spec, indent=2, sort_keys=True) + "\n"


def main(argv: list[str]) -> int:
    expected = render(build_spec())
    if "--check" in argv:
        if not OPENAPI_PATH.exists() or OPENAPI_PATH.read_text() != expected:
            sys.stderr.write("openapi.json is out of date: run `make openapi` and commit it\n")
            return 1
        return 0
    OPENAPI_PATH.write_text(expected)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

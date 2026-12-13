"""T-ARC-03 (part): no ``async def`` in ``app/`` but ``raw_body`` and middlewares (CR-7 P7-3)."""

import ast
from pathlib import Path

import pytest

from tests.oracles.catalogue import REPO_ROOT

# (path relative to the repository, function name): the documented exceptions of 06 B-2.
ALLOWED = frozenset({("app/api/routers/stripe_events.py", "raw_body")})
# CR-7 P7-3: an ASGI callable is a coroutine, so the middleware module is allowed as a whole.
ALLOWED_MODULES = frozenset({"app/api/middleware.py"})


def async_functions(root: Path, base: Path) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(), filename=str(path))
        found.extend(
            (path.relative_to(base).as_posix(), node.name)
            for node in ast.walk(tree)
            if isinstance(node, ast.AsyncFunctionDef)
        )
    return found


@pytest.mark.tid("T-ARC-03")
def test_t_arc_03_app_has_no_async_def() -> None:
    offenders = [
        f
        for f in async_functions(REPO_ROOT / "app", REPO_ROOT)
        if f not in ALLOWED and f[0] not in ALLOWED_MODULES
    ]
    assert offenders == []


def test_detector_finds_an_async_def(tmp_path: Path) -> None:
    (tmp_path / "bad.py").write_text("async def route() -> None:\n    return None\n")
    assert async_functions(tmp_path, tmp_path) == [("bad.py", "route")]

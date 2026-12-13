"""T-MIG-05: the previous release's integration tests pass on this release's schema (07 §4, 01 §9).

    python -m scripts.expand_contract --previous <git ref>     (make expand-contract PREVIOUS=<ref>)

1. Start a PostgreSQL 18 container, the tests' image.
2. Check out the previous release in a git worktree. With its code and its migrations, bring two
   databases to its head: ``seeded`` (plus its seed data) and ``template``.
3. With this checkout, upgrade both to this release's head: the upgrade must work on existing rows.
4. Run the previous release's integration tests on clones of ``template`` (tests/conftest.py,
   T-MIG-05 mode). The tests expect an empty database, so they do not use ``seeded``.

The previous release needs ``scripts/db_setup.py`` (M2 and later). ``--seed`` adds step 2's seed
(``scripts/seed_local.py --dsn``); it is opt-in (``make expand-contract SEED=--seed``).
"""

import argparse
import os
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
POSTGRES_IMAGE = "postgres:18"  # tests/conftest.py
# tests/conftest.py: the previous release's tests log in with it (a throwaway container).
ROLE_PASSWORD = "sabeel-test"  # noqa: S105
DATABASES = ("seeded", "template")


def _run(args: list[str], cwd: Path, env: Mapping[str, str] | None = None) -> None:
    # Fixed argument lists built here; the git ref is passed as one argument, never to a shell.
    print(f"expand_contract: {' '.join(args)}  (in {cwd})", flush=True)
    subprocess.run(args, cwd=cwd, env={**os.environ, **(env or {})}, check=True)  # noqa: S603


def _uv(worktree: Path, *args: str) -> list[str]:
    return ["uv", "run", "--frozen", "--directory", str(worktree), *args]


def _setup(checkout: Path, admin_dsn: str, database: str) -> None:
    command = ["python", "-m", "scripts.db_setup", "--admin-dsn", admin_dsn]
    command += ["--database", database, "--password", ROLE_PASSWORD]
    _run(_uv(checkout, *command), checkout, {"SABEEL_ENVIRONMENT": "ci"})


def run(previous: str, *, seed: bool, pytest_args: list[str]) -> None:
    from testcontainers.community.postgres import PostgresContainer

    with (
        tempfile.TemporaryDirectory(prefix="sabeel-t-mig-05-") as tmp,
        PostgresContainer(POSTGRES_IMAGE, driver=None) as container,
    ):
        worktree = Path(tmp) / "previous"
        admin_dsn = (
            f"host={container.get_container_host_ip()} "
            f"port={container.get_exposed_port(container.port)} "
            f"user={container.username} password={container.password}"
        )
        _run(["git", "worktree", "add", "--detach", str(worktree), previous], REPO)
        try:
            for database in DATABASES:
                _setup(worktree, admin_dsn, database)
            if seed:
                dsn = f"{admin_dsn} dbname=seeded"
                _run(_uv(worktree, "python", "-m", "scripts.seed_local", "--dsn", dsn), worktree)
            for database in DATABASES:
                _setup(REPO, admin_dsn, database)
            tests = _uv(worktree, "pytest", "tests/integration", "-p", "no:cacheprovider")
            _run(
                [*tests, *pytest_args],
                worktree,
                {"TEST_POSTGRES_DSN": admin_dsn, "TEST_TEMPLATE_DATABASE": "template"},
            )
        finally:
            _run(["git", "worktree", "remove", "--force", str(worktree)], REPO)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--previous", required=True, help="git ref of the previous release")
    parser.add_argument("--seed", action="store_true", help="seed with the previous release")
    parser.add_argument("pytest_args", nargs="*", help="extra pytest arguments, after --")
    args = parser.parse_args(argv)
    if args.previous.startswith("-"):
        parser.error("--previous takes a git ref")
    try:
        run(args.previous, seed=args.seed, pytest_args=args.pytest_args)
    except subprocess.CalledProcessError as error:
        sys.stderr.write(f"expand_contract: T-MIG-05 failed: {error}\n")
        return 1
    print(f"expand_contract: T-MIG-05 passed ({args.previous} tests on this release's schema)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

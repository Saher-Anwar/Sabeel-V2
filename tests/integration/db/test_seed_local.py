"""``scripts/seed_local.py`` (CR-6 §2.4): seeds once, then changes nothing; local and CI only."""

from collections.abc import Callable

import psycopg
from scripts import seed_local

from tests.conftest import Database


def counts(dsn: str) -> tuple[int, int, int, int]:
    with psycopg.connect(dsn) as conn:
        row = conn.execute(
            "SELECT (SELECT count(*) FROM app.app_user),"
            " (SELECT count(*) FROM app.role_assignment),"
            " (SELECT count(*) FROM app.teacher), (SELECT count(*) FROM app.stripe_account)"
        ).fetchone()
    assert row is not None
    return row


def test_seed_local_seeds_once(database: Database, environ: Callable[..., None]) -> None:
    environ(SABEEL_ENVIRONMENT="ci")
    assert seed_local.main(["--dsn", database.dsn]) == 0
    assert counts(database.dsn) == (6, 5, 1, 3)
    assert seed_local.main(["--dsn", database.dsn]) == 0
    assert counts(database.dsn) == (6, 5, 1, 3)


def test_seed_local_refuses_deployed_environments(
    database: Database, environ: Callable[..., None]
) -> None:
    environ(SABEEL_ENVIRONMENT="dev")
    assert seed_local.main(["--dsn", database.dsn]) == 2
    assert counts(database.dsn) == (0, 0, 0, 0)

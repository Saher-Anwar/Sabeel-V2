"""Set up a local or CI database: roles, schema, then ``alembic upgrade head`` as app_migrator.

    python -m scripts.db_setup --admin-dsn "host=localhost user=sabeel password=…" --database sabeel

The login roles get ``--password`` (``SABEEL_DB_PASSWORD``): password auth exists only in local
and CI (06 §2.5). ``DB_ADMIN_DSN`` has no ``SABEEL_`` prefix because it is not an app setting.
Deployed databases use IAM and are not set up by this script (gap G-20). Used by the test
fixtures, ``make up`` and the T-MIG-05 harness (scripts/expand_contract.py).
"""

import argparse
import os
import sys

import psycopg
from app.db.engine import DbTarget, build_engine
from app.db.migrate import upgrade_to_head
from app.db.roles import MIGRATOR, cluster_sql, database_sql
from psycopg import conninfo, sql

ALLOWED_ENVIRONMENTS = ("local", "ci")


def prepare(admin_dsn: str, database: str, password: str) -> None:
    """Create ``database`` if missing, then the roles and its ACLs (idempotent)."""
    with psycopg.connect(admin_dsn, dbname="postgres", autocommit=True) as admin:
        exists = admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (database,))
        if exists.fetchone() is None:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
        for statement in cluster_sql(password):
            admin.execute(statement)
    with psycopg.connect(admin_dsn, dbname=database, autocommit=True) as admin:
        for statement in database_sql(database):
            admin.execute(statement)


def migrate(admin_dsn: str, database: str, password: str) -> str | None:
    params = conninfo.conninfo_to_dict(admin_dsn)
    target = DbTarget(
        host=str(params.get("host", "localhost")),
        port=int(params.get("port") or 5432),
        database=database,
        user=MIGRATOR,
        sslmode="prefer",
    )
    engine = build_engine(target, lambda: password)
    try:
        with engine.begin() as connection:
            return upgrade_to_head(connection)
    finally:
        engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--admin-dsn", default=os.environ.get("DB_ADMIN_DSN"))
    parser.add_argument("--database", default=os.environ.get("SABEEL_DB_NAME", "sabeel"))
    parser.add_argument("--password", default=os.environ.get("SABEEL_DB_PASSWORD"))
    parser.add_argument("--no-migrate", action="store_true", help="roles and schema only")
    args = parser.parse_args(argv)
    environment = os.environ.get("SABEEL_ENVIRONMENT")  # no default: never assume local
    if environment not in ALLOWED_ENVIRONMENTS:
        sys.stderr.write(f"db_setup: set SABEEL_ENVIRONMENT to local or ci, not {environment!r}\n")
        return 2
    if not args.admin_dsn or not args.password:
        sys.stderr.write("db_setup: --admin-dsn and --password (or their env vars) are required\n")
        return 2
    prepare(args.admin_dsn, args.database, args.password)
    if not args.no_migrate:
        revision = migrate(args.admin_dsn, args.database, args.password)
        print(f"db_setup: {args.database} at revision {revision}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

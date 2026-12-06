"""Postgres roles of 05 §7 and 01 A-6, as the SQL an administrator runs before the first migration.

* ``app_owner`` (NOLOGIN) owns schema ``app`` and every object in it.
* ``app_migrator`` runs DDL by ``SET ROLE app_owner``; it does not inherit the owner's rights.
  Its ``search_path`` stays the default: migrations name ``app`` explicitly, and Alembic compares
  schemas wrongly when the target schema is the connection's default one.
* ``app_api``, ``app_worker``, ``app_jobs`` get DML through the default privileges the migrations
  set; ``search_path`` and timeouts are role settings, never ``SET`` per request.

``cluster_sql`` runs once per server, ``database_sql`` once per database (database ACLs are not
copied by ``CREATE DATABASE … TEMPLATE``). Both are idempotent. How they run on RDS is gap G-20.
"""

import re

SCHEMA = "app"
OWNER = "app_owner"
MIGRATOR = "app_migrator"
STATEMENT_TIMEOUT = {"app_api": "10s", "app_worker": "30s", "app_jobs": "120s"}
RUNTIME_ROLES = tuple(STATEMENT_TIMEOUT)
LOGIN_ROLES = (*RUNTIME_ROLES, MIGRATOR)
LOCK_TIMEOUT = "5s"  # 05 §6
IDLE_IN_TRANSACTION_TIMEOUT = "30s"

_IDENTIFIER = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")


def _create_role(name: str, options: str) -> str:
    return (
        f"DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{name}') "
        f"THEN CREATE ROLE {name} {options}; END IF; END $$"
    )


def _literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def cluster_sql(password: str | None = None) -> list[str]:
    """Roles and their settings. ``password`` only for local and CI; RDS uses IAM (``rds_iam``)."""
    statements = [_create_role(OWNER, "NOLOGIN")]
    statements += [_create_role(role, "LOGIN") for role in LOGIN_ROLES]
    statements.append(f"GRANT {OWNER} TO {MIGRATOR} WITH INHERIT FALSE, SET TRUE")
    roles = ", ".join(LOGIN_ROLES)
    statements.append(
        "DO $$ BEGIN IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'rds_iam') "
        f"THEN GRANT rds_iam TO {roles}; END IF; END $$"
    )
    for role in LOGIN_ROLES:
        auth = f"PASSWORD {_literal(password)}" if password else "PASSWORD NULL"
        statements.append(f"ALTER ROLE {role} {auth}")
        statements.append(f"ALTER ROLE {role} SET lock_timeout = '{LOCK_TIMEOUT}'")
    for role, timeout in STATEMENT_TIMEOUT.items():
        statements.append(f"ALTER ROLE {role} SET search_path = {SCHEMA}")
        statements.append(f"ALTER ROLE {role} SET statement_timeout = '{timeout}'")
        statements.append(
            f"ALTER ROLE {role} SET idle_in_transaction_session_timeout = "
            f"'{IDLE_IN_TRANSACTION_TIMEOUT}'"
        )
    return statements


def database_sql(database: str) -> list[str]:
    """CONNECT (and nothing else, not even TEMP) on one database, and schema ``app`` owned by
    ``app_owner`` with USAGE for the login roles."""
    if not _IDENTIFIER.match(database):
        raise ValueError(f"not a plain database name: {database!r}")
    roles = ", ".join(LOGIN_ROLES)
    return [
        f'REVOKE ALL ON DATABASE "{database}" FROM PUBLIC',
        f'GRANT CONNECT ON DATABASE "{database}" TO {roles}',
        f"CREATE SCHEMA IF NOT EXISTS {SCHEMA} AUTHORIZATION {OWNER}",
        f"REVOKE ALL ON SCHEMA {SCHEMA} FROM PUBLIC",
        f"GRANT USAGE ON SCHEMA {SCHEMA} TO {roles}",
    ]

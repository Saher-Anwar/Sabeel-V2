"""Grants of 05 §7: what the runtime roles may and may not do (T-MIG-04, T-NFR-06)."""

import psycopg
import pytest
from app.db.models import AppUser, AuditEvent
from app.db.roles import RUNTIME_ROLES
from app.db.uow import UnitOfWork
from app.domain.enums import ActorType
from psycopg import errors
from sqlalchemy import func, select, text
from sqlalchemy.exc import ProgrammingError

from tests.conftest import Database
from tests.factories import make_user
from tests.oracles.constraints import load

DML = ("SELECT", "INSERT", "UPDATE", "DELETE")
NEVER = ("TRUNCATE", "REFERENCES", "TRIGGER")

DDL_ATTEMPTS = (
    "CREATE TABLE app.intruder (id int)",
    "CREATE TABLE public.intruder (id int)",
    "CREATE TEMP TABLE intruder (id int)",
    "CREATE SCHEMA intruder",
    "CREATE FUNCTION app.intruder() RETURNS int LANGUAGE sql AS 'SELECT 1'",
    "CREATE INDEX intruder ON app.job_run (status)",
    "ALTER TABLE app.job_run ADD COLUMN intruder int",
    "DROP TABLE app.job_run",
    "TRUNCATE app.job_run",
    "ALTER TYPE app.audience ADD VALUE 'intruder'",
)


def privileges(database: Database, role: str) -> dict[str, set[str]]:
    """Table → privileges ``role`` holds, for every table of schema ``app``."""
    with psycopg.connect(database.dsn) as conn:
        found = conn.execute(
            "SELECT c.relname, p.privilege FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "CROSS JOIN unnest(%s::text[]) AS p(privilege) "
            "WHERE n.nspname = 'app' AND c.relkind = 'r' "
            "AND has_table_privilege(%s, c.oid, p.privilege)",
            (list(DML + NEVER), role),
        ).fetchall()
        tables = conn.execute(
            "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'app' AND c.relkind = 'r'"
        ).fetchall()
    held: dict[str, set[str]] = {name: set() for (name,) in tables}
    for table, privilege in found:
        held[table].add(privilege)
    return held


@pytest.mark.tid("T-MIG-04")
@pytest.mark.release_schema
@pytest.mark.parametrize("role", RUNTIME_ROLES)
def test_t_mig_04_runtime_roles_have_dml_on_app_tables_only(database: Database, role: str) -> None:
    held = privileges(database, role)
    expected = {table: set(DML) for table in load().tables}
    expected["audit_event"] = {"SELECT", "INSERT"}
    expected["alembic_version"] = set()
    assert held == expected


@pytest.mark.tid("T-MIG-04")
@pytest.mark.parametrize("role", RUNTIME_ROLES)
def test_t_mig_04_no_runtime_role_can_run_ddl(database: Database, role: str) -> None:
    with psycopg.connect(database.dsn_as(role)) as conn:
        for statement in DDL_ATTEMPTS:
            with pytest.raises(errors.InsufficientPrivilege), conn.transaction():
                conn.execute(statement)
        attributes = conn.execute(
            "SELECT rolsuper, rolcreatedb, rolcreaterole, rolbypassrls FROM pg_roles "
            "WHERE rolname = current_user"
        ).fetchone()
    assert attributes == (False, False, False, False)


@pytest.mark.tid("T-MIG-04")
@pytest.mark.parametrize(
    ("role", "statement_ms"), [("app_api", 10_000), ("app_worker", 30_000), ("app_jobs", 120_000)]
)
def test_t_mig_04_role_settings_come_from_alter_role(
    database: Database, role: str, statement_ms: int
) -> None:
    with psycopg.connect(database.dsn_as(role)) as conn:
        settings: dict[str, str] = dict(
            conn.execute(
                "SELECT name, setting FROM pg_settings WHERE name IN ('search_path', "
                "'statement_timeout', 'lock_timeout', 'idle_in_transaction_session_timeout')"
            ).fetchall()
        )
    assert settings == {
        "search_path": "app",
        "statement_timeout": str(statement_ms),
        "lock_timeout": "5000",  # 05 §6
        "idle_in_transaction_session_timeout": "30000",
    }


@pytest.mark.tid("T-MIG-04")
def test_t_mig_04_only_app_jobs_may_purge_and_only_beyond_seven_years(database: Database) -> None:
    with psycopg.connect(database.dsn) as admin:
        admin.execute(
            "INSERT INTO app.audit_event (occurred_at, actor_type, action, entity_type, entity_id) "
            "VALUES (now() - interval '8 years', 'system', 'test.old', 'test', '1'), "
            "(now(), 'system', 'test.new', 'test', '2')"
        )
    with (
        psycopg.connect(database.dsn_as("app_api")) as api,
        pytest.raises(errors.InsufficientPrivilege),
    ):
        api.execute("SELECT app.purge_audit(now() - interval '8 years')")
    with psycopg.connect(database.dsn_as("app_jobs")) as jobs:
        with pytest.raises(errors.InvalidParameterValue, match="not older than 7 years"):
            jobs.execute("SELECT app.purge_audit(now() - interval '6 years')")
        jobs.rollback()
        (deleted,) = jobs.execute(  # type: ignore[misc]
            "SELECT app.purge_audit(now() - interval '7 years' - interval '1 day')"
        ).fetchone()
        jobs.commit()
        remaining = jobs.execute("SELECT action FROM app.audit_event").fetchall()
    assert deleted == 1
    assert remaining == [("test.new",)]


# --- T-NFR-06 ------------------------------------------------------------------------------------


def _create_user_with_audit(uow: UnitOfWork, *, fail: bool) -> None:
    with uow.transaction() as tx:
        user = make_user(tx.session)
        tx.session.add(
            AuditEvent(
                actor_type=ActorType.SYSTEM,
                action="app_user.created",
                entity_type="app_user",
                entity_id=str(user.id),
            )
        )
        tx.session.flush()
        if fail:
            raise RuntimeError("the action fails after the audit row was written")


def _counts(uow: UnitOfWork) -> tuple[int, int]:
    with uow.read() as tx:
        users = tx.session.scalar(select(func.count()).select_from(AppUser))
        events = tx.session.scalar(select(func.count()).select_from(AuditEvent))
    return int(users or 0), int(events or 0)


@pytest.mark.tid("T-NFR-06")
def test_t_nfr_06_the_audit_row_commits_and_rolls_back_with_the_action(api: UnitOfWork) -> None:
    with pytest.raises(RuntimeError):
        _create_user_with_audit(api, fail=True)
    assert _counts(api) == (0, 0)
    _create_user_with_audit(api, fail=False)
    assert _counts(api) == (1, 1)


@pytest.mark.tid("T-NFR-06")
@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE app.audit_event SET action = 'tampered'",
        "DELETE FROM app.audit_event",
        "TRUNCATE app.audit_event",
    ],
)
def test_t_nfr_06_the_app_role_cannot_change_or_delete_audit_rows(
    api: UnitOfWork, statement: str
) -> None:
    _create_user_with_audit(api, fail=False)
    with pytest.raises(ProgrammingError) as caught, api.transaction() as tx:
        tx.session.execute(text(statement))
    assert isinstance(caught.value.orig, errors.InsufficientPrivilege)

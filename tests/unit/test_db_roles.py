"""The role bootstrap SQL of 05 §7 (run against Postgres by the integration tests)."""

import pytest
from app.db.roles import LOGIN_ROLES, cluster_sql, database_sql


def test_without_a_password_the_login_roles_have_none_and_use_iam() -> None:
    statements = cluster_sql()
    assert all(f"ALTER ROLE {role} PASSWORD NULL" in statements for role in LOGIN_ROLES)
    assert any("GRANT rds_iam TO" in s for s in statements)


def test_a_password_is_quoted_as_a_literal() -> None:
    statements = cluster_sql("it's")
    assert "ALTER ROLE app_api PASSWORD 'it''s'" in statements


def test_only_runtime_roles_get_search_path_and_statement_timeouts() -> None:
    statements = cluster_sql()
    assert "ALTER ROLE app_api SET statement_timeout = '10s'" in statements
    assert "ALTER ROLE app_jobs SET statement_timeout = '120s'" in statements
    assert not any(s.startswith("ALTER ROLE app_migrator SET search_path") for s in statements)


@pytest.mark.parametrize("name", ['x"; DROP DATABASE y; --', "Upper", ""])
def test_database_sql_refuses_names_that_need_quoting(name: str) -> None:
    with pytest.raises(ValueError, match="plain database name"):
        database_sql(name)

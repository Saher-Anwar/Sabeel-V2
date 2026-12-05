"""Integration-level smoke test: real PostgreSQL 18, one database per test (07 T-2)."""

import psycopg

from tests.conftest import TEMPLATE_DATABASE, Database


def test_database_is_postgres_18_and_private_to_the_test(database: Database) -> None:
    with psycopg.connect(database.dsn) as connection:
        version = connection.execute("SHOW server_version_num").fetchone()
        assert version is not None
        assert str(version[0]).startswith("18"), version
        connection.execute("CREATE TABLE only_here (id int)")
        connection.commit()


def test_a_second_test_gets_a_clean_clone_of_the_template(database: Database) -> None:
    with psycopg.connect(database.dsn) as connection:
        found = connection.execute("SELECT to_regclass('only_here')").fetchone()
        assert found == (None,)
        name = connection.execute("SELECT current_database()").fetchone()
        assert name == (database.name,)
        assert database.name != TEMPLATE_DATABASE

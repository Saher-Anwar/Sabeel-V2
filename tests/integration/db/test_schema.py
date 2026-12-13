"""The migrated schema against the 05 DBML, table by table (T-MIG-02), and FK indexes (T-MIG-03).

The expected side comes only from the DBML (``tests/oracles/constraints.py``). CHECKs and indexes
are compared semantically: the oracle's SQL is created as a probe next to the real object, and
Postgres deparses both (``pg_get_constraintdef``, ``pg_get_indexdef``); the probe is rolled back.
"""

import re
import uuid
from collections import Counter
from collections.abc import Iterator
from typing import Any

import psycopg
import pytest
from psycopg import sql

from tests.conftest import PostgresServer
from tests.oracles.constraints import SCHEMA, Index, Table, load

pytestmark = pytest.mark.release_schema

DBML = load()
ENUMS = frozenset(DBML.enums)
VERSION_TABLE = "alembic_version"


@pytest.fixture(scope="module")
def schema_dsn(postgres_server: PostgresServer, template_database: str) -> Iterator[str]:
    """One read-mostly clone of the template for this module (probes are rolled back)."""
    name = f"s_{uuid.uuid4().hex}"
    with psycopg.connect(postgres_server.dsn("postgres"), autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}" TEMPLATE "{template_database}"')
    try:
        yield postgres_server.dsn(name)
    finally:
        with psycopg.connect(postgres_server.dsn("postgres"), autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture
def pg(schema_dsn: str) -> Iterator[psycopg.Connection]:
    with psycopg.connect(schema_dsn) as conn, conn.transaction(force_rollback=True):
        yield conn


def rows(pg: psycopg.Connection, query: str, *params: object) -> list[tuple[Any, ...]]:
    return pg.execute(query, params).fetchall()


def scalar(pg: psycopg.Connection, query: str, *params: object) -> Any:
    row = pg.execute(query, params).fetchone()
    assert row is not None
    return row[0]


def default_value(expression: str | None) -> str | None:
    """``'en'::character varying`` → ``en``; ``now()`` and ``0`` stay as they are."""
    if expression is None:
        return None
    match = re.fullmatch(r"'(.*)'::[\w. ]+", expression)
    return match[1] if match else expression


def anonymous(indexdef: str) -> str:
    return re.sub(r"INDEX \S+ ON", "INDEX ? ON", indexdef)


def probe_index(pg: psycopg.Connection, index: Index) -> str:
    pg.execute(index.create_sql("oracle_probe"))
    indexdef = scalar(pg, "SELECT pg_get_indexdef('app.oracle_probe'::regclass)")
    pg.execute("DROP INDEX app.oracle_probe")
    return anonymous(indexdef)


def probe_check(pg: psycopg.Connection, table: str, expression: str) -> str:
    pg.execute(
        sql.SQL("ALTER TABLE {} ADD CONSTRAINT oracle_probe CHECK ({}) NOT VALID").format(
            sql.Identifier(SCHEMA, table),
            sql.SQL(expression),
        )
    )
    definition = scalar(
        pg,
        "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
        "WHERE conname = 'oracle_probe' AND conrelid = %s::regclass",
        f"{SCHEMA}.{table}",
    )
    pg.execute(
        sql.SQL("ALTER TABLE {} DROP CONSTRAINT oracle_probe").format(sql.Identifier(SCHEMA, table))
    )
    return str(definition).removesuffix(" NOT VALID")


_CONSTRAINTS = """
SELECT c.conname, c.contype,
       ARRAY(SELECT a.attname FROM unnest(c.conkey) WITH ORDINALITY k(n, i)
             JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k.n ORDER BY k.i),
       f.relname,
       ARRAY(SELECT a.attname FROM unnest(c.confkey) WITH ORDINALITY k(n, i)
             JOIN pg_attribute a ON a.attrelid = c.confrelid AND a.attnum = k.n ORDER BY k.i),
       c.confdeltype, pg_get_constraintdef(c.oid)
  FROM pg_constraint c
  JOIN pg_class t ON t.oid = c.conrelid
  LEFT JOIN pg_class f ON f.oid = c.confrelid
 WHERE c.conrelid = %s::regclass
"""


# --- T-MIG-02: the whole schema -----------------------------------------------------------------


@pytest.mark.tid("T-MIG-02")
def test_t_mig_02_every_dbml_table_exists_and_no_other(pg: psycopg.Connection) -> None:
    tables = rows(
        pg,
        "SELECT c.relname, c.relkind FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = 'app' AND c.relkind IN ('r', 'p', 'v', 'm', 'f')",
    )
    assert {name for name, _ in tables} - {VERSION_TABLE} == set(DBML.tables)
    assert len(DBML.tables) == 60


@pytest.mark.tid("T-MIG-02")
def test_t_mig_02_enum_types_have_the_dbml_labels_in_order(pg: psycopg.Connection) -> None:
    enums = rows(
        pg,
        "SELECT t.typname, array_agg(e.enumlabel ORDER BY e.enumsortorder) FROM pg_type t "
        "JOIN pg_enum e ON e.enumtypid = t.oid JOIN pg_namespace n ON n.oid = t.typnamespace "
        "WHERE n.nspname = 'app' GROUP BY t.typname",
    )
    assert {name: tuple(labels) for name, labels in enums} == DBML.enums


@pytest.mark.tid("T-MIG-02")
def test_t_mig_02_foreign_keys_are_the_dbml_refs(pg: psycopg.Connection) -> None:
    found = rows(
        pg,
        "SELECT c.conname, t.relname, "
        "ARRAY(SELECT a.attname FROM unnest(c.conkey) WITH ORDINALITY k(n, i) JOIN pg_attribute a "
        "      ON a.attrelid = c.conrelid AND a.attnum = k.n ORDER BY k.i), f.relname, "
        "ARRAY(SELECT a.attname FROM unnest(c.confkey) WITH ORDINALITY k(n, i) JOIN pg_attribute a "
        "      ON a.attrelid = c.confrelid AND a.attnum = k.n ORDER BY k.i), c.confdeltype "
        "FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
        "JOIN pg_class f ON f.oid = c.confrelid JOIN pg_namespace n ON n.oid = t.relnamespace "
        "WHERE c.contype = 'f' AND n.nspname = 'app'",
    )
    actual = Counter((t, tuple(c), f, tuple(fc), d) for _, t, c, f, fc, d in found)
    expected = Counter(
        (r.table, r.columns, r.ref_table, r.ref_columns, r.confdeltype) for r in DBML.refs
    )
    assert actual == expected
    names = {name: (t, tuple(c)) for name, t, c, *_ in found}
    for ref in DBML.refs:
        if ref.name:
            assert names.get(ref.name) == (ref.table, ref.columns), ref.name


@pytest.mark.tid("T-MIG-02")
def test_t_mig_02_updated_at_is_touched_on_every_table_that_has_it(
    pg: psycopg.Connection,
) -> None:
    triggers = rows(
        pg,
        "SELECT c.relname, t.tgname, pg_get_triggerdef(t.oid) FROM pg_trigger t "
        "JOIN pg_class c ON c.oid = t.tgrelid JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = 'app' AND NOT t.tgisinternal",
    )
    expected = {
        t.name for t in DBML.tables.values() if any(c.name == "updated_at" for c in t.columns)
    }
    assert {table for table, _, _ in triggers} == expected
    for _, name, definition in triggers:
        assert name == "touch_updated_at"
        assert "BEFORE UPDATE" in str(definition)
        assert "FOR EACH ROW EXECUTE FUNCTION app.touch_updated_at()" in str(definition)


@pytest.mark.tid("T-MIG-02")
def test_t_mig_02_sequence_and_functions_exist(pg: psycopg.Connection) -> None:
    sequence = scalar(pg, "SELECT to_regclass('app.membership_number_seq')::text")
    assert sequence == "app.membership_number_seq"
    functions = dict(
        rows(
            pg,
            "SELECT p.proname, p.prosecdef FROM pg_proc p "
            "JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'app'",
        )
    )
    assert functions == {"touch_updated_at": False, "purge_audit": True}


# --- T-MIG-02: table by table ------------------------------------------------------------------


@pytest.mark.tid("T-MIG-02")
@pytest.mark.parametrize("name", sorted(DBML.tables))
def test_t_mig_02_table_matches_the_dbml(pg: psycopg.Connection, name: str) -> None:
    table = DBML.tables[name]
    relation = f"{SCHEMA}.{name}"

    columns = rows(
        pg,
        "SELECT a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull, "
        "pg_get_expr(d.adbin, d.adrelid) FROM pg_attribute a LEFT JOIN pg_attrdef d "
        "ON d.adrelid = a.attrelid AND d.adnum = a.attnum "
        "WHERE a.attrelid = %s::regclass AND a.attnum > 0 AND NOT a.attisdropped ORDER BY a.attnum",
        relation,
    )
    actual_columns = [
        (col, str(pg_type).removeprefix("app."), not_null, default_value(default))
        for col, pg_type, not_null, default in columns
    ]
    expected_columns = [
        (c.name, c.pg_type(ENUMS), c.not_null or c.name in table.primary_key, c.default)
        for c in table.columns
    ]
    assert actual_columns == expected_columns

    constraints = rows(pg, _CONSTRAINTS, relation)
    (pk,) = [tuple(cols) for _, kind, cols, *_ in constraints if kind == "p"]
    assert pk == table.primary_key

    checks = {con: str(definition) for con, kind, *_, definition in constraints if kind == "c"}
    assert set(checks) == {c.name for c in table.checks}
    for check in table.checks:
        assert checks[check.name] == probe_check(pg, name, check.expression), check.name

    _assert_indexes(pg, table)


def _assert_indexes(pg: psycopg.Connection, table: Table) -> None:
    indexes = rows(
        pg,
        "SELECT i.relname, pg_get_indexdef(i.oid), x.indisprimary FROM pg_index x "
        "JOIN pg_class i ON i.oid = x.indexrelid WHERE x.indrelid = %s::regclass",
        f"{SCHEMA}.{table.name}",
    )
    actual = {str(n): anonymous(str(d)) for n, d, primary in indexes if not primary}
    named = [i for i in table.indexes if i.name and not i.pk]
    for index in named:
        assert index.name in actual, index.name
        assert actual.pop(str(index.name)) == probe_index(pg, index), index.name
    # What is left are the unnamed column-level uniques of the DBML, and nothing else.
    unique_columns = [c.name for c in table.columns if c.unique and not c.pk]
    expected = sorted(
        probe_index(pg, Index(table.name, (col,), unique=True)) for col in unique_columns
    )
    assert sorted(actual.values()) == expected


# --- T-MIG-03 ------------------------------------------------------------------------------------


def exempt(column: str, ref_table: str) -> bool:
    """05 §5: actor columns, media references and the receipt year are deliberately unindexed."""
    return (
        (column.endswith("_by") and ref_table == "app_user")
        or (column.endswith("_media_id") and ref_table == "media_object")
        or (column == "tax_year" and ref_table == "receipt_counter")
    )


@pytest.mark.tid("T-MIG-03")
def test_t_mig_03_every_foreign_key_has_an_index_led_by_its_first_column(
    pg: psycopg.Connection,
) -> None:
    fks = rows(
        pg,
        "SELECT c.conname, t.relname, a.attname, f.relname, EXISTS ("
        "  SELECT 1 FROM pg_index i WHERE i.indrelid = c.conrelid AND i.indpred IS NULL"
        "  AND i.indkey[0] = c.conkey[1]) "
        "FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
        "JOIN pg_class f ON f.oid = c.confrelid "
        "JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1] "
        "JOIN pg_namespace n ON n.oid = t.relnamespace "
        "WHERE c.contype = 'f' AND n.nspname = 'app'",
    )
    assert len(fks) == len(DBML.refs)
    unindexed = [
        f"{table}.{column} ({name})"
        for name, table, column, ref_table, indexed in fks
        if not indexed and not exempt(str(column), str(ref_table))
    ]
    assert unindexed == []
    exempted = [fk for fk in fks if exempt(str(fk[2]), str(fk[3]))]
    assert exempted, "the exemption rule matched nothing: the query or the rule is wrong"

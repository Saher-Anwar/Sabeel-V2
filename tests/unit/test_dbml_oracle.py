"""The DBML oracle that T-MIG-02/03 compare the migrated schema with (05 DBML)."""

import pytest

from tests.oracles.constraints import (
    Column,
    load,
    parse,
    parse_settings,
    split_top_level,
    translate_predicate,
)


def test_the_dbml_has_60_tables_48_enums_and_124_refs() -> None:
    schema = load()
    assert len(schema.tables) == 60  # 05 D-1, CR-3
    assert len(schema.enums) == 48
    assert len(schema.refs) == 124
    grouped = {t for tables in schema.groups.values() for t in tables}
    assert set(schema.tables) - grouped == {"role_program_scope", "stripe_account_ignored"}


@pytest.mark.parametrize(
    ("note", "sql"),
    [
        ("UNIQUE partial WHERE phone_e164 IS NOT NULL", "phone_e164 IS NOT NULL"),
        ("partial WHERE resolved_at IS NULL", "resolved_at IS NULL"),
        ("UNIQUE partial WHERE status <> dropped (legacy rule kept)", "status <> 'dropped'"),
        (
            "UNIQUE partial WHERE status IN (submitted, approved): one live aid request",
            "status IN ('submitted', 'approved')",
        ),
        (
            "UNIQUE partial WHERE kind = membership AND status NOT IN (canceled, x) \N{EN DASH} y",
            "kind = 'membership' AND status NOT IN ('canceled', 'x')",
        ),
        ("sweeper partial WHERE status = queued; admin failed list", "status = 'queued'"),
    ],
)
def test_partial_index_notes_become_sql_and_trailing_prose_is_dropped(note: str, sql: str) -> None:
    assert translate_predicate(note) == sql


def test_a_note_without_where_has_no_predicate_and_a_bad_one_raises() -> None:
    assert translate_predicate("NULLS NOT DISTINCT") is None
    with pytest.raises(ValueError, match="no predicate"):
        translate_predicate("partial WHERE ???")


def test_settings_split_outside_quotes_backticks_and_brackets() -> None:
    assert split_top_level("a, 'b, c', `f(x, y)`, [d, e]") == ["a", "'b, c'", "`f(x, y)`", "[d, e]"]
    settings = parse_settings("[pk, not null, default: 'en', note: 'x [y], z']")
    assert settings == {"pk": "", "not null": "", "default": "en", "note": "x [y], z"}
    with pytest.raises(ValueError, match="bad settings"):
        parse_settings("pk")


def test_indexes_described_only_in_notes_are_found() -> None:
    by_name = {i.name: i for i in load().named_indexes()}
    assert by_name["uq_role_name"].elements == ("lower(name)",)
    assert by_name["uq_category_name"].elements == ("lower(name)",)  # prose after ")." ignored
    current = by_name["uq_membership_current"]
    assert (current.table, current.unique, current.where) == (
        "membership",
        True,
        "status <> 'ended'",
    )
    assert by_name["uq_program_offering"].nulls_not_distinct
    assert by_name["ix_notification_status"].where == "status = 'queued'"
    assert not by_name["ix_notification_status"].unique


def test_columns_map_to_the_types_format_type_prints() -> None:
    enums = frozenset(load().enums)
    assert Column("a", "varchar(320)").pg_type(enums) == "character varying(320)"
    assert Column("a", "char(3)").pg_type(enums) == "character(3)"
    assert Column("a", "timestamptz").pg_type(enums) == "timestamp with time zone"
    assert Column("a", "smallint[]").pg_type(enums) == "smallint[]"
    assert Column("a", "audience").pg_type(enums) == "audience"


def test_composite_keys_and_refs() -> None:
    schema = load()
    assert schema.tables["attendance"].primary_key == ("conducted_class_id", "student_id")
    assert schema.tables["app_user"].primary_key == ("id",)
    ref = next(r for r in schema.refs if r.name == "fk_aggregate_item_receipt")
    assert ref.columns == ("receipt_id", "item_type", "app_user_id", "tax_year")
    assert ref.ref_columns == ("id", "type", "app_user_id", "tax_year")
    assert (ref.on_delete, ref.confdeltype) == ("restrict", "r")


def test_unexpected_lines_are_refused() -> None:
    with pytest.raises(ValueError, match="unexpected line"):
        parse("Tabel x {\n}\n")

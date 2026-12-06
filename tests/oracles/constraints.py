"""The 05 DBML as data: the oracle for T-MIG-02/03, parsed from the file, never from the models.

DBML cannot express partial, ``NULLS NOT DISTINCT`` and expression indexes, so 05 writes them in
notes (``UNIQUE partial WHERE status IN (a, b)``, ``UNIQUE expression index uq_x ON (lower(x))``).
This module turns those notes into SQL. The tests then let Postgres deparse both sides, so the
comparison does not depend on how the baseline spells a predicate.
"""

import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DBML = REPO_ROOT / "docs" / "proposed" / "05-data-model.dbml"
SCHEMA = "app"

TYPES = {
    "uuid": "uuid",
    "text": "text",
    "date": "date",
    "time": "time without time zone",
    "timestamptz": "timestamp with time zone",
    "boolean": "boolean",
    "smallint": "smallint",
    "int": "integer",
    "bigint": "bigint",
    "jsonb": "jsonb",
    "bytea": "bytea",
    "smallint[]": "smallint[]",
}
ON_DELETE = {"restrict": "r", "cascade": "c", "set null": "n"}


@dataclass(frozen=True)
class Column:
    name: str
    type: str
    pk: bool = False
    unique: bool = False
    not_null: bool = False
    default: str | None = None
    note: str = ""

    def pg_type(self, enums: frozenset[str]) -> str:
        """The type as ``format_type()`` prints it (enum types without the schema)."""
        if self.type in enums:
            return self.type
        if match := re.fullmatch(r"varchar\((\d+)\)", self.type):
            return f"character varying({match[1]})"
        if match := re.fullmatch(r"char\((\d+)\)", self.type):
            return f"character({match[1]})"
        return TYPES[self.type]


@dataclass(frozen=True)
class Index:
    """One entry of an ``indexes`` block, or an index described only in a note."""

    table: str
    elements: tuple[str, ...]
    name: str | None = None
    pk: bool = False
    unique: bool = False
    where: str | None = None
    nulls_not_distinct: bool = False

    def create_sql(self, name: str) -> str:
        """``CREATE INDEX`` for this index under another name (Postgres then deparses it)."""
        unique = "UNIQUE " if self.unique else ""
        nnd = " NULLS NOT DISTINCT" if self.nulls_not_distinct else ""
        where = f" WHERE {self.where}" if self.where else ""
        cols = ", ".join(self.elements)
        return f"CREATE {unique}INDEX {name} ON {SCHEMA}.{self.table} ({cols}){nnd}{where}"


@dataclass(frozen=True)
class Check:
    table: str
    name: str
    expression: str


@dataclass(frozen=True)
class Ref:
    name: str | None
    table: str
    columns: tuple[str, ...]
    ref_table: str
    ref_columns: tuple[str, ...]
    on_delete: str

    @property
    def confdeltype(self) -> str:
        return ON_DELETE[self.on_delete]


@dataclass(frozen=True)
class Table:
    name: str
    columns: tuple[Column, ...]
    indexes: tuple[Index, ...]
    checks: tuple[Check, ...]
    note: str = ""

    def column(self, name: str) -> Column:
        return next(c for c in self.columns if c.name == name)

    @property
    def primary_key(self) -> tuple[str, ...]:
        for index in self.indexes:
            if index.pk:
                return index.elements
        return tuple(c.name for c in self.columns if c.pk)


@dataclass(frozen=True)
class Schema:
    enums: dict[str, tuple[str, ...]]
    tables: dict[str, Table]
    refs: tuple[Ref, ...]
    groups: dict[str, tuple[str, ...]]

    def named_indexes(self) -> list[Index]:
        """Every index 05 names: ``indexes`` entries plus the note-only ones."""
        return [i for t in self.tables.values() for i in t.indexes if i.name and not i.pk]


# --- parsing ----------------------------------------------------------------------------------

_HEAD = re.compile(r"^(Enum|Table|TableGroup) (\w+)\b")
_REF = re.compile(
    r"^Ref(?: (?P<name>\w+))?: (?P<t>\w+)\.(?P<c>\w+|\([\w, ]+\)) > "
    r"(?P<rt>\w+)\.(?P<rc>\w+|\([\w, ]+\)) \[delete: (?P<action>[a-z ]+)\]$"
)
_COND = re.compile(
    r"(?P<col>[a-z_][a-z0-9_]*)\s+(?:"
    r"(?P<isnull>IS(?:\s+NOT)?\s+NULL)"
    r"|(?P<op>=|<>)\s+(?P<val>[a-z_][a-z0-9_]*)"
    r"|(?P<inop>(?:NOT\s+)?IN)\s*\((?P<vals>[a-z0-9_,\s]+)\))"
)
_AND = re.compile(r"\s+AND\s+")
_EXPRESSION_INDEX = re.compile(r"UNIQUE expression index (\w+) ON \(")
_COLUMN_PARTIAL = re.compile(r"UNIQUE partial (\w+) WHERE ")


def split_top_level(text: str) -> list[str]:
    """Split on commas outside quotes, backticks and brackets."""
    parts: list[str] = []
    depth, quote, start = 0, "", 0
    for i, ch in enumerate(text):
        if quote:
            quote = "" if ch == quote else quote
        elif ch in "'`":
            quote = ch
        elif ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(text[start:i].strip())
            start = i + 1
    parts.append(text[start:].strip())
    return [p for p in parts if p]


def parse_settings(text: str) -> dict[str, str]:
    """``[pk, not null, default: 'en', note: '...']`` → ``{"pk": "", "not null": "", ...}``."""
    text = text.strip()
    if not text:
        return {}
    if not (text.startswith("[") and text.endswith("]")):
        raise ValueError(f"bad settings: {text!r}")
    settings: dict[str, str] = {}
    for item in split_top_level(text[1:-1]):
        key, sep, value = item.partition(":")
        settings[key.strip()] = _unquote(value.strip()) if sep else ""
    return settings


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1]
    return value


def _cols(text: str) -> tuple[str, ...]:
    return tuple(c.strip() for c in text.strip("()").split(","))


def translate_predicate(note: str) -> str | None:
    """SQL for the ``WHERE`` clause of a partial-index note; trailing prose is ignored."""
    _, sep, rest = note.partition("WHERE ")
    if not sep:
        return None
    conditions: list[str] = []
    pos = 0
    while match := _COND.match(rest, pos):
        col = match["col"]
        if match["isnull"]:
            conditions.append(f"{col} {' '.join(match['isnull'].split())}")
        elif match["op"]:
            conditions.append(f"{col} {match['op']} '{match['val']}'")
        else:
            values = ", ".join(f"'{v.strip()}'" for v in match["vals"].split(","))
            conditions.append(f"{col} {' '.join(match['inop'].split())} ({values})")
        pos = match.end()
        if not (more := _AND.match(rest, pos)):
            break
        pos = more.end()
    if not conditions:
        raise ValueError(f"no predicate in note: {note!r}")
    return " AND ".join(conditions)


def _balanced(text: str, start: int) -> str:
    """The text inside the parenthesis that opens at ``text[start - 1]``."""
    depth = 1
    for i in range(start, len(text)):
        depth += {"(": 1, ")": -1}.get(text[i], 0)
        if depth == 0:
            return text[start:i]
    raise ValueError(f"unbalanced: {text!r}")


def _index(table: str, line: str) -> Index:
    target, _, settings_text = line.partition(" [")
    settings = parse_settings(f"[{settings_text}" if settings_text else "")
    note = settings.get("note", "")
    return Index(
        table=table,
        elements=_cols(target),
        name=settings.get("name"),
        pk="pk" in settings,
        unique="unique" in settings or note.startswith("UNIQUE"),
        where=translate_predicate(note) if "partial" in note else None,
        nulls_not_distinct=note == "NULLS NOT DISTINCT",
    )


def _check(table: str, line: str) -> Check:
    match = re.fullmatch(r"`(?P<expr>[^`]+)` \[name: '(?P<name>\w+)'\]", line)
    if not match:
        raise ValueError(f"bad check: {line!r}")
    return Check(table=table, name=match["name"], expression=match["expr"])


def _column(line: str) -> Column:
    name, _, rest = line.partition(" ")
    col_type, _, settings_text = rest.partition(" ")
    settings = parse_settings(settings_text)
    default = settings.get("default")
    return Column(
        name=name,
        type=col_type,
        pk="pk" in settings,
        unique="unique" in settings,
        not_null="not null" in settings,
        default=default.strip("`") if default is not None else None,
        note=settings.get("note", ""),
    )


def _note_indexes(table: str, note: str, columns: tuple[Column, ...]) -> list[Index]:
    """Indexes 05 describes only in prose: ``lower()`` uniques and a column-note partial unique."""
    found: list[Index] = []
    for match in _EXPRESSION_INDEX.finditer(note):
        expr = _balanced(note, match.end())
        found.append(Index(table=table, elements=(expr,), name=match[1], unique=True))
    for column in columns:
        if partial := _COLUMN_PARTIAL.search(column.note):
            where = translate_predicate(column.note)
            found.append(
                Index(table, (column.name,), name=partial[1], unique=True, where=where),
            )
    return found


def _table(name: str, body: list[str]) -> Table:
    columns: list[Column] = []
    indexes: list[Index] = []
    checks: list[Check] = []
    note = ""
    block = ""
    for line in body:
        if line in ("indexes {", "checks {"):
            block = line.split()[0]
        elif line == "}":
            block = ""
        elif block == "indexes":
            indexes.append(_index(name, line))
        elif block == "checks":
            checks.append(_check(name, line))
        elif line.startswith("Note:"):
            note = _unquote(line.removeprefix("Note:").strip())
        else:
            columns.append(_column(line))
    indexes.extend(_note_indexes(name, note, tuple(columns)))
    return Table(name, tuple(columns), tuple(indexes), tuple(checks), note)


def parse(text: str) -> Schema:
    enums: dict[str, tuple[str, ...]] = {}
    tables: dict[str, Table] = {}
    groups: dict[str, tuple[str, ...]] = {}
    refs: list[Ref] = []
    lines = [line.split(" //")[0].strip() for line in text.splitlines()]
    lines = [line for line in lines if line and not line.startswith("//")]
    i = 0
    while i < len(lines):
        line = lines[i]
        if match := _REF.match(line):
            refs.append(
                Ref(
                    name=match["name"],
                    table=match["t"],
                    columns=_cols(match["c"]),
                    ref_table=match["rt"],
                    ref_columns=_cols(match["rc"]),
                    on_delete=match["action"],
                )
            )
            i += 1
            continue
        head = _HEAD.match(line)
        if not head:
            raise ValueError(f"unexpected line: {line!r}")
        kind, name = head[1], head[2]
        end = _block_end(lines, i)
        body = lines[i + 1 : end]
        if kind == "Enum":
            enums[name] = tuple(v.split(" [")[0] for v in body)
        elif kind == "TableGroup":
            groups[name] = tuple(body)
        else:
            tables[name] = _table(name, body)
        i = end + 1
    return Schema(enums, tables, tuple(refs), groups)


def _block_end(lines: list[str], start: int) -> int:
    """The ``}`` that closes a block; a table's ``indexes {}`` and ``checks {}`` close first."""
    depth = 0
    for i in range(start, len(lines)):
        depth += lines[i].endswith("{") - (lines[i] == "}")
        if depth == 0:
            return i
    raise ValueError("unclosed table")


@cache
def load() -> Schema:
    """The parsed 05 DBML."""
    return parse(DBML.read_text())

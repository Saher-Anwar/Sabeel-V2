"""The permission oracle: 02 §2 (permissions by default role) and the Auth column of 02 §3.

Tests compare the code against these tables, never against the code's own constants, so a
change on one side alone fails (07 T-AUZ-01).
"""

import re
from dataclasses import dataclass
from functools import cache

from tests.oracles.catalogue import REPO_ROOT

API_DOC = REPO_ROOT / "docs" / "proposed" / "02-api.md"

ROLES = ("Admin", "SchoolAdmin", "Accounting", "Committee", "Teacher")
SIGNED_IN = "Any signed-in"
_PERMISSION_ROW = re.compile(r"^\| `([a-z_.]+)` \| [^|]+ \|((?: [^|]+ \|){6})$", re.MULTILINE)
_ROUTE_ROW = re.compile(
    r"^\| ((?:GET|POST|PUT|PATCH|DELETE)(?:, (?:GET|POST|PUT|PATCH|DELETE))*) \| `([^`]+)` \|"
    r" [^|]+ \| ([^|]+) \|",
    re.MULTILINE,
)
_SIMPLE = re.compile(r"^`([a-z_.]+)`(?:, own)?$")
_PARAM = re.compile(r"\{[^}]+\}")


def _text() -> str:
    return API_DOC.read_text()


@cache
def role_permissions() -> dict[str, frozenset[str]]:
    """Stored permissions of each default role; ``self`` is not stored (CR-7 §2.2)."""
    held: dict[str, set[str]] = {role: set() for role in (*ROLES, SIGNED_IN)}
    for permission, cells in _PERMISSION_ROW.findall(_text()):
        if permission == "self":
            continue
        marks = [cell.strip() for cell in cells.strip(" |").split("|")]
        for role, mark in zip((*ROLES, SIGNED_IN), marks, strict=True):
            if mark == "✓" or mark == "own classrooms":
                held[role].add(permission)
    return {role: frozenset(p) for role, p in held.items()}


def template(path: str) -> str:
    """``/v1/admin/roles/{role_id}`` and ``/v1/admin/roles/{id}`` compare equal."""
    return _PARAM.sub("{}", path)


@dataclass(frozen=True)
class RouteAccess:
    """``access`` is ``public``, ``any``, ``self``, a permission, or ``None`` when the cell is
    a rule the oracle does not model (purpose-based, creator, alternatives)."""

    cell: str
    access: str | None


@cache
def route_access() -> dict[tuple[str, str], RouteAccess]:
    """(method, path template) → the Auth column of 02 §3; ``same`` repeats the row above."""
    found: dict[tuple[str, str], RouteAccess] = {}
    previous: RouteAccess | None = None
    section = _text().split("## 3. Endpoints", 1)[1].split("## 4.", 1)[0]
    for methods, path, raw in _ROUTE_ROW.findall(section):
        cell = raw.strip()
        if cell == "same" and previous is not None:
            access = previous
        else:
            access = RouteAccess(cell, _access(cell))
        previous = access
        for method in methods.split(", "):
            found[(method, template(path))] = access
    return found


def _access(cell: str) -> str | None:
    if cell.startswith("public") and "(" not in cell:
        return "public"
    if cell.startswith("public (`catalog.manage` sees all)"):
        return "public"
    if cell in ("`self`", "`self`, own"):
        return "self"
    if cell in ("`any`", "`any`, own"):
        return "any"
    simple = _SIMPLE.match(cell)
    return simple.group(1) if simple else None


def holds(role: str | None, access: str, limited: bool = False) -> bool:
    """May ``role`` (``None`` = anonymous) pass the route's check? ``limited``: program types."""
    if access == "public":
        return True
    if role is None:
        return False
    if access in ("any", "self"):
        return True
    permissions = role_permissions()[role]
    if limited and not access.startswith("school."):
        return False
    return access in permissions


_STRIPE_ITEM = re.compile(r"`(GET|POST|PUT|PATCH|DELETE) ([^`]+)`")


@cache
def stripe_routes() -> list[tuple[str, str]]:
    """The 11 user routes of 02 API-R2 (``…`` stands for an elided path prefix)."""
    row = next(line for line in _text().splitlines() if line.startswith("| API-R2 |"))
    listed = row.split("synchronously:", 1)[1].split("(plus", 1)[0]
    return [(method, path) for method, path in _STRIPE_ITEM.findall(listed)]


def same_route(doc: tuple[str, str], code: tuple[str, str]) -> bool:
    """Does a doc route (``/checkout-sessions/{id}``, ``…/payment-method``) name a code route?"""
    method, path = doc
    wanted = template(path if path.startswith("…") else f"/v1{path}")
    if method != code[0]:
        return False
    actual = template(code[1])
    return actual.endswith(wanted[1:]) if wanted.startswith("…") else actual == wanted

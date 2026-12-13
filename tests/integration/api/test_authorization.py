"""T-AUZ-01 (generated matrix), T-AUZ-03 (403 half): roles by every route, expected from 02 §2.

The expectations come from ``tests/oracles/permissions.py`` (the 02 tables), the roles from the
database as migration 0002 seeded them. A request carries no body and random ids, so an allowed
caller gets a 4xx other than 401/403 (400, 404, 422, 428) and nothing changes.
"""

import uuid

import pytest
from app.api.router import PUBLIC_ROUTES, api_routes
from app.db.models import Role, RolePermission
from app.domain.enums import ProgramType
from sqlalchemy import select

from tests.integration.api.conftest import Caller, Harness
from tests.oracles.permissions import ROLES, holds, role_permissions, route_access, template

CALLERS = (*ROLES, "WeekendSchoolAdmin", "signed-in", "anonymous")
_PARAM = "{"


def endpoints(harness: Harness) -> list[tuple[str, str]]:
    found = []
    for route in api_routes(harness.app.routes):
        for method in sorted(route.methods or ()):
            found.append((method, route.path))
    return sorted(found)


def concrete(path: str) -> str:
    parts = [str(uuid.uuid4()) if p.startswith(_PARAM) else p for p in path.split("/")]
    return "/".join(parts)


def caller_for(harness: Harness, name: str) -> tuple[Caller, str | None, bool]:
    """The caller, the oracle's role name and whether it is limited to program types."""
    if name == "anonymous":
        return harness.anonymous(), None, False
    if name == "signed-in":
        return harness.user(), "Any signed-in", False
    if name == "WeekendSchoolAdmin":
        school = sorted(p for p in role_permissions()["SchoolAdmin"] if p.startswith("school."))
        harness.role(name, school, [ProgramType.WEEKEND])
        return harness.user(name), "SchoolAdmin", True
    return harness.user(name), name, False


def test_the_seeded_roles_equal_02_section_2(harness: Harness) -> None:
    with harness.uow.read() as tx:
        rows = tx.session.execute(
            select(Role.name, RolePermission.permission)
            .join(RolePermission, RolePermission.role_id == Role.id)
            .where(Role.is_system)
        ).all()
    seeded: dict[str, set[str]] = {}
    for name, permission in rows:
        seeded.setdefault(name, set()).add(permission)
    assert seeded == {role: set(role_permissions()[role]) for role in ROLES}


@pytest.mark.tid("T-AUZ-01")
@pytest.mark.parametrize("name", CALLERS)
def test_t_auz_01_matrix(harness: Harness, name: str) -> None:
    caller, oracle_role, limited = caller_for(harness, name)
    documented = route_access()
    wrong = []
    for method, path in endpoints(harness):
        access = documented[(method, template(path))].access
        assert access is not None
        allowed = holds(oracle_role, access, limited)
        status = caller.http.request(method, concrete(path)).status_code
        expected = "allowed" if allowed else ("401" if oracle_role is None else "403")
        got = "allowed" if status not in (401, 403) else str(status)
        if got != expected:
            wrong.append(f"{method} {path}: expected {expected}, got {status}")
    assert not wrong, "\n".join(wrong)


@pytest.mark.tid("T-AUZ-03")
def test_t_auz_03_no_permission_anywhere_is_403_and_public_routes_stay_open(
    harness: Harness,
) -> None:
    caller = harness.user("Committee")
    for method, path in endpoints(harness):
        if (method, path) in PUBLIC_ROUTES:
            continue
        access = route_access()[(method, template(path))].access
        if access in ("any", "self") or holds("Committee", str(access)):
            continue
        response = caller.http.request(method, concrete(path))
        assert response.status_code == 403, f"{method} {path}"
        assert response.json()["code"] == "forbidden"
    assert harness.anonymous().http.get("/v1/health").status_code == 200

"""The permission catalogue, grant union and Principal (02 §2, 08 P2-42)."""

import uuid

import pytest
from app.domain.enums import ProgramType
from app.domain.errors import PermissionDenied, ValidationFailed
from app.domain.rbac.permissions import (
    DESCRIPTIONS,
    Access,
    Grant,
    Permission,
    RoleGrant,
    check_scopable,
    parse_permissions,
    union,
)
from app.domain.rbac.principal import Principal

WEEKEND = frozenset({ProgramType.WEEKEND})
WEEKDAY = frozenset({ProgramType.WEEKDAY})


def test_there_are_16_permissions_each_described() -> None:
    assert len(Permission) == 16
    assert set(DESCRIPTIONS) == set(Permission)
    assert {p for p in Permission if p.scopable} == {
        p for p in Permission if p.startswith("school.")
    }


def test_union_adds_limits_and_an_unlimited_role_wins() -> None:
    grants = union(
        [
            RoleGrant(frozenset({Permission.SCHOOL_READ}), WEEKEND),
            RoleGrant(frozenset({Permission.SCHOOL_READ, Permission.SCHOOL_AID}), WEEKDAY),
            RoleGrant(frozenset({Permission.SCHOOL_AID}), frozenset()),
            RoleGrant(frozenset({Permission.SCHOOL_AID}), WEEKEND),
        ]
    )
    assert grants[Permission.SCHOOL_READ] == Grant(Permission.SCHOOL_READ, WEEKEND | WEEKDAY)
    assert grants[Permission.SCHOOL_AID] == Grant(Permission.SCHOOL_AID, None)
    assert grants[Permission.SCHOOL_READ].covers(ProgramType.WEEKDAY)
    assert not grants[Permission.SCHOOL_READ].covers(ProgramType.HAFIZ_BOYS)
    assert grants[Permission.SCHOOL_AID].covers(ProgramType.HAFIZ_BOYS)


def test_parse_permissions_names_the_unknown_index() -> None:
    assert parse_permissions(["users.read", "users.read"]) == {Permission.USERS_READ}
    with pytest.raises(ValidationFailed) as raised:
        parse_permissions(["users.read", "users.write"])
    assert (raised.value.pointer, raised.value.field_code) == (
        "/permissions/1",
        "unknown_permission",
    )


def test_a_limited_role_holds_only_school_permissions() -> None:
    check_scopable({Permission.CATALOG_MANAGE}, [])
    check_scopable({Permission.SCHOOL_READ}, [ProgramType.WEEKEND])
    with pytest.raises(ValidationFailed) as raised:
        check_scopable({Permission.SCHOOL_READ, Permission.CATALOG_MANAGE}, [ProgramType.WEEKEND])
    assert raised.value.field_code == "permission_not_scopable"


def test_principal_denies_by_default() -> None:
    held = Grant(Permission.SCHOOL_READ, WEEKEND)
    principal = Principal(uuid.uuid4(), {Permission.SCHOOL_READ: held})
    assert all(principal.holds(access) for access in Access)
    assert principal.holds(Permission.SCHOOL_READ)
    assert not principal.holds(Permission.RBAC_MANAGE)
    assert principal.grant(Permission.SCHOOL_READ) is held
    with pytest.raises(PermissionDenied):
        principal.grant(Permission.RBAC_MANAGE)

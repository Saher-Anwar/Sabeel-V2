"""T-FR-20 (RBAC), T-AUZ-04 (revocation on the next request), T-API-06 (ETag / If-Match)."""

import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial

import psycopg
import pytest
from app.db.models import Teacher
from app.domain.enums import ProgramType
from sqlalchemy import select

from tests.conftest import Database
from tests.integration.api.conftest import Caller, Harness, claims_of, client, idem
from tests.integration.api.test_idempotency import parallel

ROLES = "/v1/admin/roles"
DEFAULT_ROLES = {"Admin", "SchoolAdmin", "Accounting", "Committee", "Teacher"}


def grant(admin: Caller, user_id: uuid.UUID | None, role_id: uuid.UUID) -> str:
    response = admin.http.post(
        "/v1/admin/role-assignments",
        json={"user_id": str(user_id), "role_id": str(role_id)},
        headers=idem(),
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def permissions_of(caller: Caller) -> set[str]:
    return {g["permission"] for g in caller.http.get("/v1/me").json()["grants"]}


def test_the_default_roles_are_seeded_by_migration_0002(harness: Harness) -> None:
    """CR-7 §2.2: five system roles; Admin holds every permission."""
    admin = harness.user("Admin")
    roles = admin.http.get("/v1/admin/roles", params={"limit": 100}).json()["items"]
    by_name = {r["name"]: r for r in roles}
    assert set(by_name) == DEFAULT_ROLES
    assert all(r["is_system"] for r in roles)
    every = {p["permission"] for p in admin.http.get("/v1/admin/permissions").json()["items"]}
    assert len(every) == 16
    assert set(by_name["Admin"]["permissions"]) == every
    assert by_name["Teacher"]["permissions"] == [
        "school.attendance",
        "school.medical",
        "school.read",
    ]


@pytest.mark.tid("T-FR-20")
def test_t_fr_20_create_a_role_from_permissions_and_assign_it(harness: Harness) -> None:
    admin = harness.user("Admin")
    staff = harness.user()

    created = admin.http.post(
        "/v1/admin/roles",
        json={"name": "Librarian", "permissions": ["content.manage", "users.read"]},
        headers=idem(),
    )
    assert created.status_code == 201
    role = created.json()
    assert created.headers["Location"] == f"/v1/admin/roles/{role['id']}"
    assert role["permissions"] == ["content.manage", "users.read"]
    assert role["program_types"] == []
    assert role["is_system"] is False

    grant(admin, staff.user_id, uuid.UUID(role["id"]))

    assert permissions_of(staff) == {"content.manage", "users.read"}
    assert staff.http.get("/v1/admin/users").status_code == 200


@pytest.mark.tid("T-FR-20")
@pytest.mark.parametrize("role", [None, "SchoolAdmin", "Accounting", "Committee", "Teacher"])
def test_t_fr_20_only_rbac_manage_assigns(harness: Harness, role: str | None) -> None:
    caller = harness.user(*([role] if role else []))
    target = harness.user()
    response = caller.http.post(
        "/v1/admin/role-assignments",
        json={"user_id": str(target.user_id), "role_id": str(harness.role_id("Admin"))},
        headers=idem(),
    )
    assert response.status_code == 403
    assert response.json()["code"] == "forbidden"
    assert permissions_of(target) == set()


@pytest.mark.tid("T-FR-20")
def test_t_fr_20_grants_from_two_roles_add_up(harness: Harness) -> None:
    weekend = harness.role("WeekendAid", ["school.read", "school.aid"], [ProgramType.WEEKEND])
    caller = harness.user("Committee")
    admin = harness.user("Admin")
    grant(admin, caller.user_id, weekend)

    grants = {
        g["permission"]: g["program_types"] for g in caller.http.get("/v1/me").json()["grants"]
    }

    assert grants == {
        "content.manage": None,
        "membership.review": None,
        "school.aid": ["weekend"],
        "school.read": ["weekend"],
    }


@pytest.mark.tid("T-FR-20")
def test_t_fr_20_an_unlimited_grant_wins_over_a_limited_one(harness: Harness) -> None:
    harness.role("WeekendRead", ["school.read"], [ProgramType.WEEKEND])
    caller = harness.user("Accounting", "WeekendRead")
    grants = {
        g["permission"]: g["program_types"] for g in caller.http.get("/v1/me").json()["grants"]
    }
    assert grants["school.read"] is None


@pytest.mark.tid("T-FR-20")
def test_t_fr_20_a_limited_role_outside_school_is_422(harness: Harness) -> None:
    admin = harness.user("Admin")
    response = admin.http.post(
        "/v1/admin/roles",
        json={
            "name": "WeekendCatalog",
            "permissions": ["school.read", "catalog.manage"],
            "program_types": ["weekend"],
        },
        headers=idem(),
    )
    assert response.status_code == 422
    assert response.json()["errors"][0]["code"] == "permission_not_scopable"


@pytest.mark.tid("T-FR-20")
def test_t_fr_20_an_unknown_permission_is_422(harness: Harness) -> None:
    admin = harness.user("Admin")
    response = admin.http.post(
        "/v1/admin/roles",
        json={"name": "Typo", "permissions": ["school.reed"]},
        headers=idem(),
    )
    assert response.status_code == 422
    assert response.json()["errors"] == [
        {
            "pointer": "/permissions/0",
            "code": "unknown_permission",
            "detail": "Not a defined permission.",
        }
    ]


@pytest.mark.tid("T-FR-20")
def test_t_fr_20_role_names_are_unique_case_insensitively(harness: Harness) -> None:
    admin = harness.user("Admin")
    response = admin.http.post(
        "/v1/admin/roles", json={"name": "admin", "permissions": []}, headers=idem()
    )
    assert response.status_code == 409
    assert response.json()["code"] == "duplicate"


@pytest.mark.tid("T-FR-20")
def test_t_fr_20_a_second_assignment_of_the_same_role_is_409(harness: Harness) -> None:
    admin = harness.user("Admin")
    target = harness.user("Committee")
    response = admin.http.post(
        "/v1/admin/role-assignments",
        json={"user_id": str(target.user_id), "role_id": str(harness.role_id("Committee"))},
        headers=idem(),
    )
    assert response.status_code == 409


@pytest.mark.tid("T-FR-20")
def test_t_fr_20_an_assignment_to_an_unknown_user_is_422(harness: Harness) -> None:
    admin = harness.user("Admin")
    response = admin.http.post(
        "/v1/admin/role-assignments",
        json={"user_id": str(uuid.uuid4()), "role_id": str(harness.role_id("Committee"))},
        headers=idem(),
    )
    assert response.status_code == 422
    assert response.json()["errors"][0] == {
        "pointer": "/user_id",
        "code": "invalid_reference",
        "detail": "No such user.",
    }


def test_a_system_role_cannot_be_deleted_and_an_assigned_role_waits(harness: Harness) -> None:
    admin = harness.user("Admin")
    system = admin.http.delete(f"/v1/admin/roles/{harness.role_id('Committee')}")
    assert (system.status_code, system.json()["code"]) == (409, "system_role")

    custom = harness.role("Temp", ["users.read"])
    holder = harness.user("Temp")
    assigned = admin.http.delete(f"/v1/admin/roles/{custom}")
    assert (assigned.status_code, assigned.json()["code"]) == (409, "role_assigned")

    [row] = admin.http.get(
        "/v1/admin/role-assignments", params={"user_id": str(holder.user_id)}
    ).json()["items"]
    assert admin.http.delete(f"/v1/admin/role-assignments/{row['id']}").status_code == 204
    assert admin.http.delete(f"/v1/admin/roles/{custom}").status_code == 204
    assert admin.http.get(f"/v1/admin/roles/{custom}").status_code == 404


@pytest.mark.tid("T-FR-08")
def test_a_teacher_assignment_creates_the_teacher_and_a_revocation_deactivates_it(
    harness: Harness,
) -> None:
    admin = harness.user("Admin")
    teacher = harness.user()
    assignment = grant(admin, teacher.user_id, harness.role_id("Teacher"))

    def active() -> list[bool]:
        with harness.uow.read() as tx:
            rows = tx.session.scalars(
                select(Teacher.is_active).where(Teacher.app_user_id == teacher.user_id)
            )
            return list(rows)

    assert active() == [True]
    assert admin.http.delete(f"/v1/admin/role-assignments/{assignment}").status_code == 204
    assert active() == [False]
    grant(admin, teacher.user_id, harness.role_id("Teacher"))
    assert active() == [True]


@pytest.mark.tid("T-AUZ-04")
def test_t_auz_04_revoking_a_role_applies_on_the_next_request(harness: Harness) -> None:
    admin = harness.user("Admin")
    reader = harness.user()
    assignment = grant(admin, reader.user_id, harness.role_id("Admin"))
    assert reader.http.get("/v1/admin/users").status_code == 200

    assert admin.http.delete(f"/v1/admin/role-assignments/{assignment}").status_code == 204

    assert reader.http.get("/v1/admin/users").status_code == 403


@pytest.mark.tid("T-AUZ-04")
def test_t_auz_04_removing_a_permission_from_a_role_applies_on_the_next_request(
    harness: Harness,
) -> None:
    role_id = harness.role("Auditors", ["users.read", "audit.read"])
    reader = harness.user("Auditors")
    admin = harness.user("Admin")
    assert reader.http.get("/v1/admin/users").status_code == 200

    etag = admin.http.get(f"/v1/admin/roles/{role_id}").headers["ETag"]
    patched = admin.http.patch(
        f"/v1/admin/roles/{role_id}",
        json={"permissions": ["audit.read"]},
        headers={"If-Match": etag},
    )
    assert patched.status_code == 200

    assert reader.http.get("/v1/admin/users").status_code == 403


@pytest.mark.tid("T-API-06")
def test_t_api_06_patch_without_if_match_is_428(harness: Harness) -> None:
    admin = harness.user("Admin")
    role_id = harness.role("Editors", ["content.manage"])
    for path, body in [("/v1/me", {"first_name": "A"}), (f"/v1/admin/roles/{role_id}", {})]:
        response = admin.http.patch(path, json=body)
        assert response.status_code == 428, path
        assert response.json()["code"] == "precondition_required"


@pytest.mark.tid("T-API-06")
@pytest.mark.parametrize("stale", ['"999"', "*", "garbage", 'W/"0"'])
def test_t_api_06_patch_with_a_stale_or_foreign_etag_is_412(harness: Harness, stale: str) -> None:
    admin = harness.user("Admin")
    role_id = harness.role("Editors", ["content.manage"])
    current = admin.http.get(f"/v1/admin/roles/{role_id}").headers["ETag"]
    if stale == current:
        pytest.skip("the stale value happens to be current")
    for path, body in [("/v1/me", {"first_name": "A"}), (f"/v1/admin/roles/{role_id}", {})]:
        response = admin.http.patch(path, json=body, headers={"If-Match": stale})
        assert response.status_code == 412, path
        assert response.json()["code"] == "precondition_failed"


@pytest.mark.tid("T-API-06")
def test_t_api_06_the_etag_moves_when_only_the_permission_list_changes(harness: Harness) -> None:
    admin = harness.user("Admin")
    role_id = harness.role("Editors", ["content.manage"])
    first = admin.http.get(f"/v1/admin/roles/{role_id}").headers["ETag"]

    changed = admin.http.patch(
        f"/v1/admin/roles/{role_id}",
        json={"permissions": ["content.manage", "users.read"]},
        headers={"If-Match": first},
    )

    assert changed.status_code == 200
    assert changed.headers["ETag"] != first
    again = admin.http.patch(
        f"/v1/admin/roles/{role_id}", json={"description": "x"}, headers={"If-Match": first}
    )
    assert again.status_code == 412


def test_a_repeated_program_type_is_stored_once(harness: Harness) -> None:
    """Found by T-API-01: duplicates hit the primary key of role_program_scope (500)."""
    admin = harness.user("Admin")
    response = admin.http.post(
        "/v1/admin/roles",
        json={
            "name": "Girls",
            "permissions": ["school.read"],
            "program_types": ["hafiz_girls"] * 2,
        },
        headers=idem(),
    )
    assert response.status_code == 201
    assert response.json()["program_types"] == ["hafiz_girls"]


@pytest.mark.tid("T-FR-20")
def test_t_fr_20_parallel_creates_of_one_name_give_one_201_and_409s(
    make_harness: Callable[[], Harness],
) -> None:
    """The name check and the insert are one step per name (code review: the loser got 500)."""
    seed = make_harness()
    admin = seed.user("Admin")
    assert admin.sub is not None
    clients = [client(make_harness().app, claims_of(admin.sub, admin.email)) for _ in range(6)]
    responses = parallel(
        [
            partial(c.post, ROLES, json={"name": "Helpers", "permissions": []}, headers=idem())
            for c in clients
        ]
    )
    assert sorted(r.status_code for r in responses) == [201, 409, 409, 409, 409, 409], [
        r.text for r in responses
    ]
    assert {r.json()["code"] for r in responses if r.status_code == 409} == {"duplicate"}


@pytest.mark.tid("T-FR-20")
def test_t_fr_20_an_assignment_racing_a_role_delete_is_422(
    harness: Harness, database: Database
) -> None:
    """The delete holds the role row; the assignment waits for it, then finds no role."""
    admin = harness.user("Admin")
    user = harness.user()
    role_id = harness.role("Temporary", ["content.manage"])
    with psycopg.connect(database.dsn) as deleter, ThreadPoolExecutor(1) as pool:
        deleter.execute("SELECT 1 FROM app.role WHERE id = %s FOR UPDATE", (role_id,))
        deleter.execute("DELETE FROM app.role WHERE id = %s", (role_id,))
        pending = pool.submit(
            admin.http.post,
            "/v1/admin/role-assignments",
            json={"user_id": str(user.user_id), "role_id": str(role_id)},
            headers=idem(),
        )
        wait_for_lock_wait(database)
        deleter.commit()
        response = pending.result(timeout=30)
    assert response.status_code == 422, response.text
    assert response.json()["errors"][0]["code"] == "invalid_reference"


def wait_for_lock_wait(database: Database) -> None:
    """Until some session of this database waits for a row lock."""
    deadline = time.monotonic() + 10
    with psycopg.connect(database.dsn, autocommit=True) as watcher:
        while time.monotonic() < deadline:
            row = watcher.execute(
                "SELECT count(*) FROM pg_stat_activity"
                " WHERE datname = current_database() AND wait_event_type = 'Lock'"
            ).fetchone()
            if row and row[0]:
                return
            time.sleep(0.02)
    pytest.fail("no session waited for the role row")

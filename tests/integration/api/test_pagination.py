"""T-API-05 (integration part): keyset pages over the real database (02 C-11)."""

import base64
import json
from collections.abc import Mapping

import pytest
from app.api.pagination import query_hash
from fastapi.testclient import TestClient

from tests.integration.api.conftest import Harness

USERS = "/v1/admin/users"


def walk(http: TestClient, params: dict[str, str], between: object = None) -> list[str]:
    """Every id over all pages; ``between()`` runs after each page."""
    seen: list[str] = []
    cursor: str | None = None
    while True:
        query = {**params, **({"cursor": cursor} if cursor else {})}
        response = http.get(USERS, params=query)
        assert response.status_code == 200, response.text
        page = response.json()
        seen += [item["id"] for item in page["items"]]
        if callable(between):
            between()
        cursor = page["next_cursor"]
        if cursor is None:
            return seen


@pytest.mark.tid("T-API-05")
def test_t_api_05_no_duplicate_or_gap_while_rows_are_inserted(harness: Harness) -> None:
    admin = harness.user("Admin")
    before = {str(harness.user().user_id) for _ in range(7)} | {str(admin.user_id)}

    seen = walk(admin.http, {"limit": "3"}, between=lambda: harness.user())

    assert len(seen) == len(set(seen))  # no duplicate
    assert before <= set(seen)  # no gap among the rows that existed


@pytest.mark.tid("T-API-05")
def test_t_api_05_pages_follow_created_desc_and_stop_with_a_null_cursor(harness: Harness) -> None:
    admin = harness.user("Admin")
    for _ in range(4):
        harness.user()
    first = admin.http.get(USERS, params={"limit": "5"}).json()
    assert len(first["items"]) == 5
    assert first["next_cursor"] is None
    created = [item["created_at"] for item in first["items"]]
    assert created == sorted(created, reverse=True)


@pytest.mark.tid("T-API-05")
def test_t_api_05_a_cursor_with_other_filters_is_400(harness: Harness) -> None:
    admin = harness.user("Admin")
    for _ in range(3):
        harness.user()
    cursor = admin.http.get(USERS, params={"limit": "1"}).json()["next_cursor"]
    assert cursor
    response = admin.http.get(USERS, params={"limit": "1", "cursor": cursor, "q": "a"})
    assert response.status_code == 400
    assert response.json()["code"] == "invalid_cursor"


@pytest.mark.tid("T-API-05")
def test_t_api_05_a_forged_cursor_never_reaches_other_rows(harness: Harness) -> None:
    """A forged position only moves inside the caller's own filter (the WHERE stays)."""
    admin = harness.user("Admin")
    harness.user(email="needle@example.test")
    cursor = admin.http.get(USERS, params={"limit": "1", "q": "needle"}).json()["next_cursor"]
    assert cursor is None
    real = admin.http.get(USERS, params={"limit": "1", "q": "nothing-matches"}).json()
    assert real == {"items": [], "next_cursor": None}
    forged_payload = {
        "v": 1,
        "keys": ["2999-01-01T00:00:00+00:00", "ffffffff-ffff-ffff-ffff-ffffffffffff"],
    }
    forged_payload["q"] = query_hash({"q": "nothing-matches", "role_id": None})
    forged = base64.urlsafe_b64encode(json.dumps(forged_payload).encode()).decode().rstrip("=")
    response = admin.http.get(
        USERS, params={"limit": "5", "q": "nothing-matches", "cursor": forged}
    )
    assert response.status_code == 200
    assert response.json()["items"] == []


def forge(keys: list[object], filters: Mapping[str, object]) -> str:
    payload = {"v": 1, "keys": keys, "q": query_hash(filters)}
    return base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")


@pytest.mark.tid("T-API-05")
@pytest.mark.parametrize(
    "keys",
    [
        ["2026-01-01T00:00:00+00:00", 5],
        [5, "ffffffff-ffff-ffff-ffff-ffffffffffff"],
        ["2026-01-01T00:00:00+00:00", ["x"]],
    ],
)
def test_t_api_05_a_cursor_with_keys_of_the_wrong_type_is_400(
    harness: Harness, keys: list[object]
) -> None:
    """The right ``q`` and wrongly typed keys: 400, not 500 (code review)."""
    admin = harness.user("Admin")
    filters = {"q": None, "role_id": None}
    response = admin.http.get(USERS, params={"cursor": forge(keys, filters)})
    assert response.status_code == 400, response.text
    assert response.json()["code"] == "invalid_cursor"


@pytest.mark.tid("T-API-05")
def test_t_api_05_an_over_long_cursor_is_400(harness: Harness) -> None:
    admin = harness.user("Admin")
    response = admin.http.get(USERS, params={"cursor": "A" * 600})
    assert response.status_code == 400
    assert response.json()["code"] == "invalid_cursor"


@pytest.mark.tid("T-API-05")
def test_t_api_05_limit_above_100_is_422(harness: Harness) -> None:
    admin = harness.user("Admin")
    assert admin.http.get(USERS, params={"limit": "100"}).status_code == 200
    response = admin.http.get(USERS, params={"limit": "101"})
    assert response.status_code == 422
    assert response.json()["errors"][0]["pointer"] == "/query/limit"


def test_users_filter_by_q_and_role(harness: Harness) -> None:
    admin = harness.user("Admin", email="boss@example.test")
    harness.user("Committee", email="c1@example.test", first_name="Khadija")
    harness.user(email="plain@example.test")
    by_role = admin.http.get(USERS, params={"role_id": str(harness.role_id("Committee"))}).json()
    assert [u["email"] for u in by_role["items"]] == ["c1@example.test"]
    by_name = admin.http.get(USERS, params={"q": "khad"}).json()
    assert [u["email"] for u in by_name["items"]] == ["c1@example.test"]
    wildcard = admin.http.get(USERS, params={"q": "%"}).json()
    assert wildcard["items"] == []  # LIKE metacharacters are escaped

"""T-FR-01: JIT ``app_user`` from ``sub`` and the email claim (CR-7 §2.1); ``/me`` read, patch."""

import re
import uuid
from datetime import UTC, datetime

import pytest
from app.db.models import AppUser
from app.domain.enums import AppUserStatus
from sqlalchemy import select

from tests.factories import make_user
from tests.integration.api.conftest import Harness

ANONYMISED_AT = datetime(2026, 1, 1, tzinfo=UTC)


def users_with(harness: Harness, email: str) -> list[tuple[uuid.UUID, uuid.UUID | None]]:
    """(id, cognito_sub) of the rows with ``email``."""
    with harness.uow.read() as tx:
        rows = tx.session.execute(
            select(AppUser.id, AppUser.cognito_sub).where(AppUser.email == email)
        )
        return [(row.id, row.cognito_sub) for row in rows]


@pytest.mark.tid("T-FR-01")
def test_t_fr_01_first_call_creates_the_user_from_sub_and_email(harness: Harness) -> None:
    sub = uuid.uuid4()
    caller = harness.signed_in(sub, "New.Parent@Example.TEST")

    response = caller.http.get("/v1/me")

    assert response.status_code == 200
    body = response.json()
    assert body["email"] == "new.parent@example.test"
    assert body["grants"] == []
    assert re.fullmatch(r'"\d+"', response.headers["ETag"])
    [(user_id, cognito_sub)] = users_with(harness, "new.parent@example.test")
    assert cognito_sub == sub
    assert caller.http.get("/v1/me").json()["id"] == str(user_id)  # no second row


@pytest.mark.tid("T-FR-01")
def test_t_fr_01_first_call_links_the_migrated_row_with_that_email(harness: Harness) -> None:
    with harness.uow.transaction() as tx:
        migrated = make_user(tx.session, email="migrated@example.test", first_name="Amina")
        migrated_id = migrated.id
    sub = uuid.uuid4()

    body = harness.signed_in(sub, "migrated@example.test").http.get("/v1/me").json()

    assert body["id"] == str(migrated_id)
    assert body["first_name"] == "Amina"
    assert users_with(harness, "migrated@example.test") == [(migrated_id, sub)]


@pytest.mark.tid("T-FR-01")
def test_t_fr_01_no_email_claim_on_a_first_call_is_403(harness: Harness) -> None:
    response = harness.signed_in(uuid.uuid4(), None).http.get("/v1/me")
    assert response.status_code == 403
    assert response.json()["code"] == "email_unverified"


@pytest.mark.tid("T-FR-01")
def test_t_fr_01_an_email_held_by_another_sub_is_409(harness: Harness) -> None:
    owner = harness.user(email="taken@example.test")
    assert owner.http.get("/v1/me").status_code == 200

    response = harness.signed_in(uuid.uuid4(), "taken@example.test").http.get("/v1/me")

    assert response.status_code == 409
    assert response.json()["code"] == "identity_conflict"


@pytest.mark.tid("T-FR-01")
def test_t_fr_01_a_changed_email_claim_updates_the_row(harness: Harness) -> None:
    caller = harness.user(email="old@example.test")
    moved = harness.signed_in(caller.sub or uuid.uuid4(), "new@example.test")

    assert moved.http.get("/v1/me").json()["email"] == "new@example.test"
    assert users_with(harness, "old@example.test") == []


@pytest.mark.tid("T-FR-01")
def test_t_fr_01_a_changed_email_held_by_another_row_is_kept(harness: Harness) -> None:
    harness.user(email="other@example.test")
    caller = harness.user(email="mine@example.test")
    moved = harness.signed_in(caller.sub or uuid.uuid4(), "other@example.test")

    assert moved.http.get("/v1/me").json()["email"] == "mine@example.test"


@pytest.mark.tid("T-FR-01")
@pytest.mark.parametrize(
    "columns",
    [
        {"status": AppUserStatus.DISABLED},
        {"status": AppUserStatus.ANONYMISED, "anonymised_at": ANONYMISED_AT, "email": None},
    ],
)
def test_t_fr_01_a_disabled_account_is_403(harness: Harness, columns: dict[str, object]) -> None:
    caller = harness.user(**columns)
    response = caller.http.get("/v1/me")
    assert response.status_code == 403
    assert response.json()["code"] == "account_disabled"


@pytest.mark.tid("T-FR-01")
def test_t_fr_01_no_claims_is_401(harness: Harness) -> None:
    response = harness.anonymous().http.get("/v1/me")
    assert response.status_code == 401
    assert response.json()["code"] == "unauthenticated"
    assert response.headers["content-type"] == "application/problem+json"


@pytest.mark.tid("T-FR-01")
def test_t_fr_01_patch_me_changes_the_profile_and_the_etag(harness: Harness) -> None:
    caller = harness.user()
    etag = caller.http.get("/v1/me").headers["ETag"]

    response = caller.http.patch(
        "/v1/me",
        json={"first_name": "Yusuf", "email_locale": "ar"},
        headers={"If-Match": etag},
    )

    assert response.status_code == 200
    user = response.json()
    assert (user["first_name"], user["email_locale"]) == ("Yusuf", "ar")
    assert response.headers["ETag"] != etag
    assert caller.http.get("/v1/me").json()["first_name"] == "Yusuf"


@pytest.mark.tid("T-FR-01")
@pytest.mark.parametrize(
    "body",
    [
        {"roles": ["Admin"]},
        {"grants": [{"permission": "rbac.manage"}]},
        {"email": "me@example.test"},
        {"status": "active"},
    ],
)
def test_t_fr_01_roles_and_identity_cannot_be_written_through_the_profile(
    harness: Harness, body: dict[str, object]
) -> None:
    caller = harness.user()
    etag = caller.http.get("/v1/me").headers["ETag"]

    response = caller.http.patch("/v1/me", json=body, headers={"If-Match": etag})

    assert response.status_code == 422
    assert response.json()["errors"][0]["code"] == "extra_forbidden"
    assert caller.http.get("/v1/me").json()["grants"] == []


@pytest.mark.tid("T-FR-01")
def test_t_fr_01_null_locale_is_refused(harness: Harness) -> None:
    caller = harness.user()
    etag = caller.http.get("/v1/me").headers["ETag"]
    response = caller.http.patch("/v1/me", json={"email_locale": None}, headers={"If-Match": etag})
    assert response.status_code == 422


def test_me_shows_the_callers_grants(harness: Harness) -> None:
    body = harness.user("Accounting").http.get("/v1/me").json()
    assert body["grants"] == [
        {"permission": "school.aid", "program_types": None},
        {"permission": "school.finance", "program_types": None},
        {"permission": "school.read", "program_types": None},
    ]

"""T-NFR-07: canary PII and a card-like number never reach the logs (04 §2.2, NFR-20, NFR-21)."""

import re
import uuid
from typing import Any

import pytest
from app.bootstrap import services_for
from app.main import create_app
from app.observability.logging import LOGGER
from app.services.container import Services
from sqlalchemy import text

from tests.fakes import FrozenClock
from tests.integration.api.conftest import SETTINGS, Harness, Logs, client, idem
from tests.integration.conftest import EngineAs

EMAIL = "canary.pii.7f3e@example.test"
NAME = "Zqcanaryname"
PHONE = "+19025559876"
CARD = "4242 4242 4242 4242"  # Luhn-valid test number
CANARIES = (EMAIL, NAME, PHONE, CARD, CARD.replace(" ", ""))


def assert_clean(text: str) -> None:
    for canary in CANARIES:
        assert canary.lower() not in text.lower(), canary


@pytest.mark.tid("T-NFR-07")
def test_t_nfr_07_requests_with_canaries_leave_no_trace_in_logs(
    harness: Harness, logs: Logs
) -> None:
    caller = harness.signed_in(uuid.uuid4(), EMAIL)
    etag = caller.http.get("/v1/me", headers={"X-Card": CARD}).headers["ETag"]
    caller.http.patch(
        "/v1/me",
        json={"first_name": NAME, "last_name": CARD, "phone": PHONE},  # phone: 422, not echoed
        headers={"If-Match": etag},
    )
    caller.http.patch("/v1/me", json={"first_name": NAME}, headers={"If-Match": etag})
    caller.http.get("/v1/me", params={"email": EMAIL, "card": CARD})  # unknown params: 422
    caller.http.post("/v1/admin/roles", json={"name": NAME}, headers=idem())

    assert logs.named("http.request")
    assert_clean(logs.text)


@pytest.mark.tid("T-NFR-07")
def test_t_nfr_07_appended_keys_and_tracebacks_are_redacted(
    engine_as: EngineAs, clock: FrozenClock, logs: Logs
) -> None:
    services = services_for(engine_as("app_api"), clock)

    class Leaky:
        def resolve(self, *_: object) -> None:
            LOGGER.append_keys(parent_email=EMAIL, child_first_name=NAME, guardian_phone=PHONE)
            raise RuntimeError(f"row ({EMAIL}, {NAME}, {CARD})")

    broken = Services(clock, services.health, Leaky(), services.rbac)  # type: ignore[arg-type]
    app = create_app(SETTINGS, build_services=lambda: broken)
    response = client(app, {"sub": str(uuid.uuid4()), "email": EMAIL}).get("/v1/me")
    LOGGER.error("canary.check", exc_info=RuntimeError(f"{EMAIL} {CARD}"))
    LOGGER.remove_keys(["parent_email", "child_first_name", "guardian_phone"])

    assert response.status_code == 500
    assert logs.named("http.unhandled")
    assert_clean(logs.text)
    assert_clean(response.text)


@pytest.mark.tid("T-NFR-07")
def test_t_nfr_07_no_canary_in_audit_events(harness: Harness) -> None:
    caller = harness.signed_in(uuid.uuid4(), EMAIL)
    etag = caller.http.get("/v1/me").headers["ETag"]
    caller.http.patch("/v1/me", json={"first_name": NAME}, headers={"If-Match": etag})
    with harness.uow.read() as tx:
        rows = tx.session.scalars(text("SELECT row_to_json(a)::text FROM app.audit_event a"))
        assert_clean(" ".join(str(row) for row in rows))


_CARD_FIELD = re.compile(r"card|pan$|^pan|cvc|cvv|exp_month|exp_year", re.IGNORECASE)


def _names(node: Any) -> list[str]:
    found: list[str] = []
    if isinstance(node, dict):
        for key, value in node.items():
            if key in ("properties",) and isinstance(value, dict):
                found += list(value)
            if key == "parameters" and isinstance(value, list):
                found += [p.get("name", "") for p in value if isinstance(p, dict)]
            found += _names(value)
    elif isinstance(node, list):
        for item in node:
            found += _names(item)
    return found


@pytest.mark.tid("T-NFR-07")
def test_t_nfr_07_the_openapi_has_no_card_fields(harness: Harness) -> None:
    names = _names(harness.app.openapi())
    assert names
    assert [n for n in names if _CARD_FIELD.search(n)] == []

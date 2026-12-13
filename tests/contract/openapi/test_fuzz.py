"""T-API-01: Schemathesis over every route in process, as an Admin, on a real database.

Positive and negative data; every response must match its schema, and every 4xx and 5xx must be
problem+json (02 C-7, C-15).
"""

from typing import Any

import pytest
import schemathesis
from hypothesis import HealthCheck, settings
from schemathesis import Case
from schemathesis.config import SchemathesisConfig

from tests.fakes import ApiGatewayScope
from tests.integration.api.conftest import Harness, claims_of

schema = schemathesis.pytest.from_fixture("api_schema")

# The designed statuses the schema cannot express: a missing If-Match is 428 (02 C-9a); valid
# shapes can still be refused by the data (opaque cursor 400, random If-Match 412, unknown
# permission or reference 422).
CONFIG = SchemathesisConfig.from_dict(
    {
        "checks": {
            "missing_required_header": {"expected-statuses": ["400", "428"]},
            "positive_data_acceptance": {
                "expected-statuses": ["2xx", "400", "404", "409", "412", "422"]
            },
        }
    }
)


@pytest.fixture
def api_schema(harness: Harness) -> Any:
    admin = harness.user("Admin")
    assert admin.sub is not None
    app = ApiGatewayScope(harness.app, claims_of(admin.sub, admin.email))
    return schemathesis.openapi.from_asgi("/openapi.json", app, config=CONFIG)


@schemathesis.check
def errors_are_problems(ctx: Any, response: Any, case: Case[Any]) -> bool | None:
    if response.status_code >= 400:
        content_type = response.headers.get("content-type", [""])
        value = content_type[0] if isinstance(content_type, list) else content_type
        assert value == "application/problem+json", f"{response.status_code} is {value}"
        body = response.json()
        assert {"type", "title", "status", "code", "request_id"} <= set(body)
        assert body["status"] == response.status_code
    return None


@pytest.mark.tid("T-API-01")
@schema.parametrize()
@settings(max_examples=30, deadline=None, suppress_health_check=list(HealthCheck))
def test_t_api_01_every_route_conforms(case: Case[Any]) -> None:
    case.call_and_validate()

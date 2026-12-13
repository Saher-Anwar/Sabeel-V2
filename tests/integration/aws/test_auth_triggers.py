"""T-FR-22 (PreSignUp phone check, moto Cognito) and the trigger half of T-FR-01 (email claim)."""

from collections.abc import Iterator
from typing import Any

import boto3
import pytest
from app.entrypoints import auth_triggers
from app.entrypoints.auth_triggers import SignUpRejectedError, handler
from moto import mock_aws

REGION = "us-east-1"
TAKEN = "+19025550100"


@pytest.fixture
def pool(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """A moto pool with one user holding ``TAKEN``; fake credentials only."""
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", REGION)
    auth_triggers.cognito.cache_clear()
    with mock_aws():
        idp = boto3.client("cognito-idp", region_name=REGION)
        pool_id = idp.create_user_pool(PoolName="sabeel-test")["UserPool"]["Id"]
        idp.admin_create_user(
            UserPoolId=pool_id,
            Username="existing@example.test",
            UserAttributes=[{"Name": "phone_number", "Value": TAKEN}],
        )
        yield pool_id
    auth_triggers.cognito.cache_clear()


@pytest.fixture
def list_users_calls(pool: str) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []
    auth_triggers.cognito().meta.events.register(
        "provide-client-params.cognito-idp.ListUsers",
        lambda params, **_: calls.append(dict(params)),
    )
    return calls


def sign_up(pool_id: str, attributes: dict[str, str], source: str = "PreSignUp_SignUp") -> Any:
    event = {
        "version": "1",
        "triggerSource": source,
        "userPoolId": pool_id,
        "userName": "new-user",
        "request": {
            "userAttributes": attributes,
            "validationData": {"phone": TAKEN},  # ignored: only the attribute counts (OQ-4)
            "clientMetadata": {"phone_number": TAKEN},
        },
        "response": {"autoConfirmUser": False, "autoVerifyEmail": False, "autoVerifyPhone": False},
    }
    return handler(event, None)


@pytest.mark.tid("T-FR-22")
def test_t_fr_22_a_new_phone_passes_with_one_list_users_call(
    pool: str, list_users_calls: list[dict[str, Any]]
) -> None:
    event = sign_up(pool, {"email": "new@example.test", "phone_number": "+19025550199"})
    assert event["response"]["autoConfirmUser"] is False  # unchanged
    assert list_users_calls == [
        {
            "UserPoolId": pool,
            "Filter": 'phone_number = "+19025550199"',
            "Limit": 1,
            "AttributesToGet": [],
        }
    ]


@pytest.mark.tid("T-FR-22")
@pytest.mark.parametrize("source", ["PreSignUp_SignUp", "PreSignUp_AdminCreateUser"])
def test_t_fr_22_a_duplicate_phone_is_rejected(
    pool: str, list_users_calls: list[dict[str, Any]], source: str
) -> None:
    with pytest.raises(SignUpRejectedError, match="already registered") as raised:
        sign_up(pool, {"email": "new@example.test", "phone_number": TAKEN}, source)
    assert TAKEN not in str(raised.value)
    assert len(list_users_calls) == 1


@pytest.mark.tid("T-FR-22")
@pytest.mark.parametrize("attributes", [{"email": "new@example.test"}, {"phone_number": ""}, {}])
def test_t_fr_22_a_missing_phone_attribute_is_rejected_without_a_call(
    pool: str, list_users_calls: list[dict[str, Any]], attributes: dict[str, str]
) -> None:
    """The phone in validationData or clientMetadata does not count (00 OQ-4)."""
    with pytest.raises(SignUpRejectedError, match="required"):
        sign_up(pool, attributes)
    assert list_users_calls == []


@pytest.mark.tid("T-FR-22")
@pytest.mark.parametrize("phone", ["9025550199", '+1" or 1=1', "+0123456789", "+1902555019912345"])
def test_t_fr_22_a_malformed_phone_is_rejected_without_a_call(
    pool: str, list_users_calls: list[dict[str, Any]], phone: str
) -> None:
    with pytest.raises(SignUpRejectedError, match="not valid"):
        sign_up(pool, {"phone_number": phone})
    assert list_users_calls == []


def token_event(attributes: dict[str, str]) -> dict[str, Any]:
    return {
        "version": "2",
        "triggerSource": "TokenGeneration_Authentication",
        "userPoolId": "ca-central-1_TEST",
        "request": {"userAttributes": attributes, "scopes": ["openid"], "groupConfiguration": {}},
        "response": {"claimsAndScopeOverrideDetails": None},
    }


@pytest.mark.tid("T-FR-01")
def test_t_fr_01_pre_token_adds_the_verified_email_lower_cased() -> None:
    event = handler(token_event({"email": " Parent@Example.TEST", "email_verified": "true"}), None)
    assert event["response"] == {
        "claimsAndScopeOverrideDetails": {
            "accessTokenGeneration": {"claimsToAddOrOverride": {"email": "parent@example.test"}}
        }
    }


@pytest.mark.tid("T-FR-01")
@pytest.mark.parametrize(
    "attributes",
    [
        {"email": "parent@example.test", "email_verified": "false"},
        {"email": "parent@example.test"},
        {"email_verified": "true"},
        {"email": "  ", "email_verified": "true"},
    ],
)
def test_t_fr_01_pre_token_adds_nothing_without_a_verified_email(
    attributes: dict[str, str],
) -> None:
    event = handler(token_event(attributes), None)
    assert event["response"] == {"claimsAndScopeOverrideDetails": None}


@pytest.mark.parametrize("source", ["UserMigration_Authentication", "CustomMessage_SignUp", ""])
def test_other_triggers_fail_closed(source: str) -> None:
    with pytest.raises(NotImplementedError):
        handler({"triggerSource": source}, None)

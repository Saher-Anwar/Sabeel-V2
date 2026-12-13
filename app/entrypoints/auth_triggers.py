"""Cognito PreSignUp, Pre Token Generation ``V2_0`` and UserMigration triggers (06 §3, CR-7).

Imports only ``boto3`` and the standard library (T-ARC-03): no database, no FastAPI, no ``app.*``,
so it starts fast and cannot reach the DB. An exception blocks the sign-up or the sign-in, which
is the safe way to fail; messages are fixed text (Cognito shows them to the user), never PII.

* PreSignUp: the phone comes only from the ``phone_number`` attribute (00 OQ-4); it must be E.164
  and unused, checked with one ``ListUsers`` call, ``Limit 1`` (01 A-5, T-FR-22).
* Pre Token Generation: adds the lower-cased ``email`` claim to the access token when the email is
  verified (CR-7 §2.1); scopes and groups are never changed.
* UserMigration runs only during the cutover (M15); until then it fails closed.
"""

import re
from functools import cache
from typing import Any

import boto3

E164 = re.compile(r"^\+[1-9][0-9]{6,14}$")  # same rule as app_user.phone_e164 (05)


class SignUpRejectedError(Exception):
    """Cognito returns the message to the client: keep it fixed and free of input."""


@cache
def cognito() -> Any:
    """The Cognito client, created on first use and reused across invocations."""
    return boto3.client("cognito-idp")


def pre_sign_up(event: dict[str, Any]) -> dict[str, Any]:
    phone = event["request"].get("userAttributes", {}).get("phone_number")
    if not phone:
        raise SignUpRejectedError("A phone number is required.")
    if not E164.match(phone):
        raise SignUpRejectedError("The phone number is not valid.")
    found = cognito().list_users(
        UserPoolId=event["userPoolId"],
        Filter=f'phone_number = "{phone}"',  # quoted safely: E164 admits only + and digits
        Limit=1,
        AttributesToGet=[],
    )
    if found.get("Users"):
        raise SignUpRejectedError("This phone number is already registered.")
    return event


def pre_token_generation(event: dict[str, Any]) -> dict[str, Any]:
    attributes = event["request"].get("userAttributes", {})
    email = attributes.get("email", "").strip().lower()
    if attributes.get("email_verified") == "true" and email:
        event["response"] = {
            "claimsAndScopeOverrideDetails": {
                "accessTokenGeneration": {"claimsToAddOrOverride": {"email": email}}
            }
        }
    return event


def handler(event: dict[str, Any], context: object) -> dict[str, Any]:
    source = str(event.get("triggerSource", ""))
    if source.startswith("PreSignUp_"):
        return pre_sign_up(event)
    if source.startswith("TokenGeneration_"):  # the pool sets lambda_version V2_0 (Terraform)
        return pre_token_generation(event)
    raise NotImplementedError(f"trigger not handled: {source[:40]}")

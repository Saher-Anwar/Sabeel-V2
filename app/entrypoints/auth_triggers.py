"""Cognito PreSignUp and UserMigration triggers (06 §3).

Imports only ``boto3`` and the standard library (T-ARC-03): no database, no FastAPI, no ``app.*``,
so it starts fast and cannot reach the DB. Placeholder: until the PreSignUp phone check lands (M3)
it refuses every request, because a trigger that errors blocks the sign-up, which is the safe way
to fail.
"""

from typing import Any


def handler(event: dict[str, Any], context: object) -> dict[str, Any]:
    """Fail closed until the trigger rules are implemented."""
    raise NotImplementedError("Cognito trigger rules are not implemented yet")

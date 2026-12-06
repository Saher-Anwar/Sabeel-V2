"""RDS IAM authentication tokens (06 §2.5, 01 A-6).

A token is a SigV4-presigned ``connect`` request, made locally from the Lambda role's
credentials: no network call. RDS checks it only when a connection opens, so the engine asks for a
new one on every connect (``app.db.engine``). It is valid for 15 minutes and is never logged.
"""

from typing import Any

import boto3


class RdsIamToken:
    """Password provider for ``build_engine``: a new token for one host, port and role per call."""

    def __init__(self, *, host: str, port: int, user: str, region: str) -> None:
        self._host = host
        self._port = port
        self._user = user
        self._region = region
        self._client: Any = boto3.client("rds", region_name=region)

    def __call__(self) -> str:
        token: str = self._client.generate_db_auth_token(
            DBHostname=self._host, Port=self._port, DBUsername=self._user, Region=self._region
        )
        return token

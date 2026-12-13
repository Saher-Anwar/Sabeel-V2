"""The RDS-managed master secret, read on each ``migrate`` run and never cached (CR-6 §2.1).

The 7-day rotation then needs no restart. The password never reaches a log or a ``repr``.
"""

import json
from dataclasses import dataclass, field

import boto3


@dataclass(frozen=True)
class MasterCredentials:
    username: str
    password: str = field(repr=False)


def read_master_credentials(secret_arn: str, region: str) -> MasterCredentials:
    client = boto3.client("secretsmanager", region_name=region)
    value = json.loads(client.get_secret_value(SecretId=secret_arn)["SecretString"])
    return MasterCredentials(username=str(value["username"]), password=str(value["password"]))

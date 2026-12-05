"""moto runs on Python 3.14 for every AWS service the tests need (07 §1, T-R4, 06 B-R4).

One real call per service, in process (no emulator container, ADR-03). These fail loudly if a moto
or botocore release breaks on 3.14, which is the cheap early signal that B-R4 asks for. Everything
goes through ``mock_aws`` with fake credentials: nothing here can reach a real AWS account.
"""

from collections.abc import Iterator
from typing import Any

import boto3
import pytest
from moto import mock_aws

REGION = "us-east-1"


@pytest.fixture
def aws(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Fake credentials and no profile, so no call can leave the process."""
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", REGION)
    with mock_aws():
        yield


def client(service: str) -> Any:
    return boto3.client(service, region_name=REGION)


def test_sqs_fifo_queue_round_trip(aws: None) -> None:
    sqs = client("sqs")
    url = sqs.create_queue(
        QueueName="sabeel-test-outbox.fifo",
        Attributes={"FifoQueue": "true", "ContentBasedDeduplication": "true"},
    )["QueueUrl"]
    sqs.send_message(QueueUrl=url, MessageBody="outbox-1", MessageGroupId="g")
    received = sqs.receive_message(QueueUrl=url)["Messages"]
    assert [m["Body"] for m in received] == ["outbox-1"]


def test_s3_presigned_url(aws: None) -> None:
    s3 = client("s3")
    s3.create_bucket(Bucket="sabeel-test-private")
    url = s3.generate_presigned_url(
        "get_object", Params={"Bucket": "sabeel-test-private", "Key": "a"}, ExpiresIn=60
    )
    assert url.startswith("https://")
    assert "Signature" in url


def test_sesv2_send_email(aws: None) -> None:
    ses = client("sesv2")
    ses.create_email_identity(EmailIdentity="no-reply@example.ca")
    response = ses.send_email(
        FromEmailAddress="no-reply@example.ca",
        Destination={"ToAddresses": ["parent@example.ca"]},
        Content={"Simple": {"Subject": {"Data": "s"}, "Body": {"Text": {"Data": "b"}}}},
    )
    assert response["MessageId"]


def test_secrets_manager_round_trip(aws: None) -> None:
    store = client("secretsmanager")
    store.create_secret(Name="sabeel/ci/test", SecretString="placeholder")
    assert store.describe_secret(SecretId="sabeel/ci/test")["Name"] == "sabeel/ci/test"


def test_cognito_user_pool(aws: None) -> None:
    cognito = client("cognito-idp")
    pool = cognito.create_user_pool(PoolName="sabeel-test")["UserPool"]
    assert cognito.describe_user_pool(UserPoolId=pool["Id"])["UserPool"]["Name"] == "sabeel-test"

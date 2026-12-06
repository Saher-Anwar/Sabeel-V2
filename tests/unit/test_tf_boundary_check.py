"""T-TF-07: the static ARN check of `tf_boundary_check` rejects what IAM CreatePolicy rejects.

SimulateCustomPolicy accepts a wildcard service ("arn:aws:*:..."); CreatePolicy does not
("Resource vendor must be fully qualified"). These tests pin the static check that closes that gap.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from scripts.tf_boundary_check import invalid_resource_arns, later_services_reserve


def _policy(*statements: dict[str, Any]) -> str:
    return json.dumps({"Version": "2012-10-17", "Statement": list(statements)})


@pytest.mark.tid("T-TF-07")
def test_arns_with_a_service_pass() -> None:
    policy = _policy(
        {"Sid": "A", "Effect": "Allow", "Action": "sns:*", "Resource": "*"},
        {
            "Sid": "B",
            "Effect": "Allow",
            "Action": "s3:*",
            "Resource": [
                "arn:aws:s3:::sabeel-dev-*",
                "arn:aws:iam::111122223333:role/*",
                "arn:aws:budgets::111122223333:budget/sabeel-dev-*",
                "arn:aws:iam::111122223333:policy/sabeel-ci-*",
                "arn:aws:ec2:*::image/*",
                "arn:aws:sns:*:111122223333:*sabeel-dev-*",
            ],
        },
        {"Sid": "C", "Effect": "Deny", "Action": "*", "NotResource": "arn:aws:ec2:*::image/*"},
    )
    assert invalid_resource_arns(policy) == []


@pytest.mark.tid("T-TF-07")
@pytest.mark.parametrize(
    "arn",
    [
        "arn:aws:*:*:111122223333:*sabeel-dev-*",
        "arn:aws:s*:*:111122223333:*sabeel-dev-*",
        "arn:aws::us-east-1:111122223333:x",
        "sabeel-dev-*",
        "arn:aws:iam:*:111122223333:*sabeel-dev-*",
        "arn:aws:iam::111122223333:*sabeel-dev-*",
        "arn:aws:budgets:us-east-1:111122223333:budget/sabeel-dev-x",
    ],
)
def test_arn_without_a_service_is_reported(arn: str) -> None:
    policy = _policy(
        {"Sid": "Own", "Effect": "Allow", "Action": "sns:*", "Resource": ["*", arn]},
        {"Sid": "Deny", "Effect": "Deny", "Action": "*", "NotResource": [arn]},
    )
    assert invalid_resource_arns(policy) == [f"Own: {arn}", f"Deny: {arn}"]


def _boundary(*names: str) -> str:
    return _policy(
        {"Sid": "ReadMetadata", "Effect": "Allow", "Action": ["sns:Get*"], "Resource": "*"},
        {
            "Sid": "OwnNamedResources",
            "Effect": "Allow",
            "Action": ["sns:*"],
            "Resource": [f"arn:aws:s3:::{n}" for n in names],
        },
    )


_PLAN = _policy(
    {"Sid": "ReadMetadata", "Effect": "Allow", "Action": ["sns:Get*", "sqs:List*"], "Resource": "*"}
)


@pytest.mark.tid("T-TF-07")
def test_reserve_counts_every_name_prefix_and_missing_read() -> None:
    one = later_services_reserve("dev", "111122223333", _boundary("sabeel-dev-*"), _PLAN)
    two = later_services_reserve(
        "dev", "111122223333", _boundary("sabeel-dev-*", "sabeel-x-*"), _PLAN
    )
    no_reads = later_services_reserve(
        "dev", "111122223333", _boundary("sabeel-dev-*"), _boundary("sabeel-dev-*")
    )
    assert two > one > no_reads > 0
    assert one - no_reads == len('"sqs:List*",')

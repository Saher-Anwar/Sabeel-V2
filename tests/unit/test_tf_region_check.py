"""T-NFR-10: the region check over `terraform show -json` finds every resource outside us-east-1.

The check itself runs on a real plan (M1: the dev stack plan; M16: every environment). These
tests pin its logic, including the cases it must reject, so a broken check cannot pass silently
(07 T-4).
"""

from __future__ import annotations

from typing import Any

import pytest
from scripts.tf_region_check import find_region_violations


def _plan(resources: list[dict[str, Any]], region: str = "us-east-1") -> dict[str, Any]:
    return {
        "configuration": {
            "provider_config": {
                "aws": {"name": "aws", "expressions": {"region": {"constant_value": region}}}
            }
        },
        "planned_values": {
            "root_module": {
                "resources": resources[:1],
                "child_modules": [{"resources": resources[1:], "child_modules": []}],
            }
        },
    }


def _res(type_: str, **values: Any) -> dict[str, Any]:
    return {"address": f"{type_}.main", "type": type_, "values": values}


@pytest.mark.tid("T-NFR-10")
def test_us_east_1_plan_passes() -> None:
    plan = _plan(
        [
            _res("aws_vpc", region="us-east-1"),
            _res("aws_subnet", region="us-east-1", availability_zone="us-east-1b"),
            _res("aws_kms_key", region="us-east-1", multi_region=False),
            _res("aws_iam_role", arn="arn:aws:iam::111122223333:role/x"),
        ]
    )
    assert find_region_violations(plan) == []


@pytest.mark.tid("T-NFR-10")
@pytest.mark.parametrize(
    ("resource", "fragment"),
    [
        (_res("aws_sqs_queue", region="us-west-2"), "region 'us-west-2'"),
        (_res("aws_subnet", availability_zone="ca-central-1a"), "availability zone"),
        (_res("aws_sns_topic", arn="arn:aws:sns:eu-west-1:111122223333:t"), "ARN in 'eu-west-1'"),
        (_res("aws_kms_key", multi_region=True), "multi-Region key"),
        (_res("aws_kms_replica_key", region="us-east-1"), "copies data or keys"),
        (_res("aws_s3_bucket_replication_configuration"), "copies data or keys"),
    ],
)
def test_resource_outside_us_east_1_is_reported(resource: dict[str, Any], fragment: str) -> None:
    problems = find_region_violations(_plan([_res("aws_vpc", region="us-east-1"), resource]))
    assert len(problems) == 1
    assert fragment in problems[0]


@pytest.mark.tid("T-NFR-10")
def test_provider_in_another_region_is_reported() -> None:
    problems = find_region_violations(_plan([], region="us-west-2"))
    assert problems == ["provider aws: region 'us-west-2', expected 'us-east-1' as a constant"]

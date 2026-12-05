"""T-NFR-10: every regional resource of a plan is in us-east-1, with no replica, cross-Region copy
or multi-Region key (NFR-22, 08 P2-23).

    terraform show -json plan.bin > plan.json
    uv run python -m scripts.tf_region_check plan.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REGION = "us-east-1"

# Resource types that exist only to copy data or keys to another region.
CROSS_REGION_TYPES = frozenset(
    {
        "aws_db_instance_automated_backups_replication",
        "aws_dynamodb_table_replica",
        "aws_kms_replica_external_key",
        "aws_kms_replica_key",
        "aws_s3_bucket_replication_configuration",
        "aws_secretsmanager_secret_replica",
    }
)


def _resources(module: dict[str, Any]) -> list[dict[str, Any]]:
    found = list(module.get("resources", []))
    for child in module.get("child_modules", []):
        found.extend(_resources(child))
    return found


def _arn_region(arn: str) -> str | None:
    parts = arn.split(":", 5)
    return parts[3] if len(parts) == 6 and parts[0] == "arn" else None


def find_region_violations(plan: dict[str, Any]) -> list[str]:
    """Every place in the plan naming a region other than us-east-1. Empty means it passes."""
    problems: list[str] = []

    for key, provider in plan.get("configuration", {}).get("provider_config", {}).items():
        if provider.get("name") != "aws":
            continue
        region = provider.get("expressions", {}).get("region", {}).get("constant_value")
        if region != REGION:
            problems.append(f"provider {key}: region {region!r}, expected {REGION!r} as a constant")

    for res in _resources(plan.get("planned_values", {}).get("root_module", {})):
        addr = res.get("address", "?")
        values: dict[str, Any] = res.get("values") or {}
        if res.get("type") in CROSS_REGION_TYPES:
            problems.append(f"{addr}: {res['type']} copies data or keys across regions")
        region = values.get("region")
        if isinstance(region, str) and region != REGION:
            problems.append(f"{addr}: region {region!r}")
        az = values.get("availability_zone")
        if isinstance(az, str) and az and not az.startswith(REGION):
            problems.append(f"{addr}: availability zone {az!r}")
        arn = values.get("arn")
        if isinstance(arn, str):
            arn_region = _arn_region(arn)
            if arn_region and arn_region != REGION:
                problems.append(f"{addr}: ARN in {arn_region!r}")
        if values.get("multi_region") is True:
            problems.append(f"{addr}: multi-Region key")
    return problems


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        sys.stderr.write("usage: python -m scripts.tf_region_check <terraform show -json output>\n")
        return 2
    plan = json.loads(Path(argv[1]).read_text())
    problems = find_region_violations(plan)
    for p in problems:
        print(f"FAIL  {p}")
    count = len(_resources(plan.get("planned_values", {}).get("root_module", {})))
    verdict = "PASS" if not problems else f"{len(problems)} problem(s)"
    print(f"T-NFR-10: {count} planned resources, {verdict}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))

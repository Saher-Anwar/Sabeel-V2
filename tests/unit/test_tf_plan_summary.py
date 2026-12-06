"""The PR plan summary counts like `terraform plan` and never prints attribute values."""

from __future__ import annotations

from typing import Any

from scripts.tf_plan_summary import summarize


def _change(address: str, *actions: str, after: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"address": address, "change": {"actions": list(actions), "after": after or {}}}


def test_counts_match_terraform_plan() -> None:
    plan = {
        "resource_changes": [
            _change("aws_vpc.main", "create"),
            _change("aws_instance.nat[0]", "delete", "create"),
            _change("aws_route.private", "update"),
            _change("aws_eip.nat", "no-op"),
            _change("data.aws_ami.nat", "read"),
            _change("aws_s3_bucket.old", "delete"),
        ]
    }
    text = summarize(plan, "dev")
    assert text.startswith("### `dev`: 2 to add, 1 to change, 2 to destroy")
    assert "-/+ aws_instance.nat[0]" in text
    assert "~ aws_route.private" in text
    assert "aws_eip.nat" not in text
    assert "data.aws_ami.nat" not in text


def test_unknown_actions_are_listed() -> None:
    text = summarize({"resource_changes": [_change("aws_s3_bucket.kept", "forget")]}, "prod")
    assert text.startswith("### `prod`: 0 to add, 0 to change, 0 to destroy")
    assert "!forget aws_s3_bucket.kept" in text


def test_no_changes() -> None:
    assert summarize({"resource_changes": [_change("aws_vpc.main", "no-op")]}, "prod") == (
        "### `prod`: no changes\n"
    )


def test_values_are_never_printed() -> None:
    plan = {
        "resource_changes": [
            _change("aws_iam_role.x", "create", after={"arn": "arn:aws:iam::111122223333:role/x"})
        ]
    }
    assert "111122223333" not in summarize(plan, "staging")

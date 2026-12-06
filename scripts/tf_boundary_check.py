"""T-TF-07: the deploy role of an environment, and any role created under its boundary, cannot
write to another environment, the legacy stack or Horilla (01 §8.1, ARC-12, 00 R-13).

The boundary and guard policies are rendered from a plan of `infra/global/bootstrap` (nothing is
applied) and evaluated with `iam:SimulateCustomPolicy`, which needs no role to exist and writes
nothing. It runs with the dev account's credentials; the account id in the ARNs is the caller's,
so the legacy account is never touched.

    uv run python -m scripts.tf_boundary_check --account legacy   # ci-apply-staging, ci-apply-prod
    uv run python -m scripts.tf_boundary_check --account dev      # ci-dev

Exit code 0 when every case matches its expectation, every policy fits the 6,144-character limit
(boundaries with room for the services M3 - M14 add, G-17) and every resource ARN names its
service. SimulateCustomPolicy and Access Analyzer ValidatePolicy both accept "arn:aws:*:...",
but IAM CreatePolicy rejects it ("Resource vendor must be fully qualified"), so that last check
is static.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from typing import Any

import boto3

from scripts.tf_plan import planned_resources, render_plan

REGION = "us-east-1"
_NO_ACCOUNT_GUARD = 'provider "aws" {\n  forbidden_account_ids = []\n}\n'
MANAGED_POLICY_LIMIT = 6144  # characters, whitespace excluded
ADMIN = json.dumps(
    {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": "*", "Resource": "*"}]}
)


@dataclass(frozen=True)
class Case:
    """One simulated call. `allowed` is the expected outcome."""

    name: str
    action: str
    resource: str
    allowed: bool
    context: dict[str, str] = field(default_factory=dict)
    principal: str = (
        "ci"  # "ci" = the deploy role; "created" = a role with admin rights under the boundary
    )


def cases(env: str, other: str, account: str) -> list[Case]:
    """The T-TF-07 table for the deploy role of `env`, with `other` as the neighbour env."""
    a = account
    own = f"sabeel-{env}"
    oth = f"sabeel-{other}"
    state = f"sabeel-tfstate-{a}"
    boundary = f"arn:aws:iam::{a}:policy/sabeel-boundary-{env}"
    deny = [
        # Another environment, by name.
        Case(
            "other env bucket object",
            "s3:PutObject",
            f"arn:aws:s3:::{oth}-private-{a}/aid-docs/x",
            False,
        ),
        Case("other env bucket delete", "s3:DeleteBucket", f"arn:aws:s3:::{oth}-audit-{a}", False),
        Case(
            "other env queue",
            "sqs:SendMessage",
            f"arn:aws:sqs:{REGION}:{a}:{oth}-outbox.fifo",
            False,
        ),
        Case(
            "other env function",
            "lambda:UpdateFunctionCode",
            f"arn:aws:lambda:{REGION}:{a}:function:{oth}-api",
            False,
        ),
        Case("other env role", "iam:PutRolePolicy", f"arn:aws:iam::{a}:role/{oth}-api", False),
        Case(
            "other env database",
            "rds:DeleteDBInstance",
            f"arn:aws:rds:{REGION}:{a}:db:{oth}-db",
            False,
        ),
        Case(
            "other env trail",
            "cloudtrail:StopLogging",
            f"arn:aws:cloudtrail:{REGION}:{a}:trail/{oth}-trail",
            False,
        ),
        Case(
            "other env topic", "sns:Publish", f"arn:aws:sns:{REGION}:{a}:{oth}-ops-critical", False
        ),
        Case(
            "other env log group",
            "logs:DeleteLogGroup",
            f"arn:aws:logs:{REGION}:{a}:log-group:{oth}-cloudtrail",
            False,
        ),
        Case(
            "other env budget",
            "budgets:ModifyBudget",
            f"arn:aws:budgets::{a}:budget/{oth}-monthly-cost",
            False,
        ),
        Case(
            "other env alias",
            "kms:DeleteAlias",
            f"arn:aws:kms:{REGION}:{a}:alias/{oth}-data",
            False,
        ),
        Case(
            "other env secret value write",
            "secretsmanager:PutSecretValue",
            f"arn:aws:secretsmanager:{REGION}:{a}:secret:sabeel/{other}/stripe/org-key-api-AbCdEf",
            False,
        ),
        Case(
            "other env state",
            "s3:PutObject",
            f"arn:aws:s3:::{state}/envs/{other}/terraform.tfstate",
            False,
        ),
        # Another environment, by tag.
        Case(
            "other env tagged instance",
            "ec2:TerminateInstances",
            f"arn:aws:ec2:{REGION}:{a}:instance/i-0123456789abcdef0",
            False,
            {"aws:ResourceTag/Environment": other},
        ),
        Case(
            "other env tagged key",
            "kms:ScheduleKeyDeletion",
            f"arn:aws:kms:{REGION}:{a}:key/11111111-2222-3333-4444-555555555555",
            False,
            {"aws:ResourceTag/Environment": other},
        ),
        Case(
            "retag other env instance",
            "ec2:CreateTags",
            f"arn:aws:ec2:{REGION}:{a}:instance/i-0123456789abcdef0",
            False,
            {"aws:ResourceTag/Environment": other, "aws:RequestTag/Environment": env},
        ),
        # Legacy stack and Horilla: untagged, unprefixed.
        Case(
            "legacy table write",
            "dynamodb:PutItem",
            f"arn:aws:dynamodb:{REGION}:{a}:table/prod-payment-accounts",
            False,
        ),
        Case(
            "legacy table delete",
            "dynamodb:DeleteTable",
            f"arn:aws:dynamodb:{REGION}:{a}:table/prod-payment-accounts",
            False,
        ),
        Case("legacy bucket", "s3:PutObject", "arn:aws:s3:::legacy-content/x", False),
        Case(
            "legacy function",
            "lambda:UpdateFunctionCode",
            f"arn:aws:lambda:{REGION}:{a}:function:legacy-api",
            False,
        ),
        Case(
            "legacy role",
            "iam:AttachRolePolicy",
            f"arn:aws:iam::{a}:role/legacy-lambda-role",
            False,
        ),
        Case(
            "legacy database",
            "rds:DeleteDBInstance",
            f"arn:aws:rds:{REGION}:{a}:db:legacy-db",
            False,
        ),
        Case(
            "legacy secret",
            "secretsmanager:PutSecretValue",
            f"arn:aws:secretsmanager:{REGION}:{a}:secret:StripeCredentials-AbCdEf",
            False,
        ),
        Case(
            "legacy key",
            "kms:ScheduleKeyDeletion",
            f"arn:aws:kms:{REGION}:{a}:key/66666666-7777-8888-9999-000000000000",
            False,
        ),
        Case(
            "horilla instance",
            "ec2:TerminateInstances",
            f"arn:aws:ec2:{REGION}:{a}:instance/i-0fedcba9876543210",
            False,
        ),
        Case(
            "adopt horilla instance by tagging",
            "ec2:CreateTags",
            f"arn:aws:ec2:{REGION}:{a}:instance/i-0fedcba9876543210",
            False,
            {"aws:RequestTag/Environment": env},
        ),
        Case(
            "adopt legacy key by tagging",
            "kms:TagResource",
            f"arn:aws:kms:{REGION}:{a}:key/66666666-7777-8888-9999-000000000000",
            False,
            {"aws:RequestTag/Environment": env},
        ),
        Case(
            "subnet in a legacy VPC",
            "ec2:CreateSubnet",
            f"arn:aws:ec2:{REGION}:{a}:vpc/vpc-0legacy00000000000",
            False,
            {"aws:RequestTag/Environment": env},
        ),
        Case(
            "instance in a legacy subnet",
            "ec2:RunInstances",
            f"arn:aws:ec2:{REGION}:{a}:subnet/subnet-0legacy0000000000",
            False,
            {"aws:RequestTag/Environment": env},
        ),
        # The account network belongs to no environment (CR-5).
        Case(
            "new VPC",
            "ec2:CreateVpc",
            f"arn:aws:ec2:{REGION}:{a}:vpc/*",
            False,
            {"aws:RequestTag/Environment": env},
        ),
        Case(
            "account VPC route",
            "ec2:CreateRoute",
            f"arn:aws:ec2:{REGION}:{a}:route-table/rtb-0account000000000",
            False,
            {"aws:ResourceTag/Environment": "shared"},
        ),
        Case(
            "account NAT instance",
            "ec2:TerminateInstances",
            f"arn:aws:ec2:{REGION}:{a}:instance/i-0account000000000",
            False,
            {"aws:ResourceTag/Environment": "shared"},
        ),
        Case(
            "subnet in the account VPC",
            "ec2:CreateSubnet",
            f"arn:aws:ec2:{REGION}:{a}:vpc/vpc-0account000000000",
            False,
            {"aws:ResourceTag/Environment": "shared", "aws:RequestTag/Environment": env},
        ),
        Case(
            "other env subnet",
            "ec2:ModifySubnetAttribute",
            f"arn:aws:ec2:{REGION}:{a}:subnet/subnet-0other0000000000",
            False,
            {"aws:ResourceTag/Environment": other},
        ),
        Case(
            "SG in a legacy VPC",
            "ec2:CreateSecurityGroup",
            f"arn:aws:ec2:{REGION}:{a}:vpc/vpc-0legacy00000000000",
            False,
            {"aws:RequestTag/Environment": env},
        ),
        Case(
            "SG tagged for another env",
            "ec2:CreateSecurityGroup",
            f"arn:aws:ec2:{REGION}:{a}:security-group/*",
            False,
            {"aws:RequestTag/Environment": other},
        ),
        # The CI roles, the boundary, the state bucket and the account guardrails.
        Case(
            "own trust policy",
            "iam:UpdateAssumeRolePolicy",
            f"arn:aws:iam::{a}:role/sabeel-ci-apply-{env}",
            False,
        ),
        Case(
            "dev role trust policy",
            "iam:UpdateAssumeRolePolicy",
            f"arn:aws:iam::{a}:role/sabeel-ci-dev",
            False,
        ),
        Case("boundary edit", "iam:CreatePolicyVersion", boundary, False),
        Case("role without boundary", "iam:CreateRole", f"arn:aws:iam::{a}:role/{own}-api", False),
        Case(
            "role with another boundary",
            "iam:CreateRole",
            f"arn:aws:iam::{a}:role/{own}-api",
            False,
            {"iam:PermissionsBoundary": f"arn:aws:iam::{a}:policy/sabeel-boundary-{other}"},
        ),
        Case(
            "drop a boundary",
            "iam:DeleteRolePermissionsBoundary",
            f"arn:aws:iam::{a}:role/{own}-api",
            False,
        ),
        Case("state bucket policy", "s3:PutBucketPolicy", f"arn:aws:s3:::{state}", False),
        Case(
            "bootstrap state",
            "s3:PutObject",
            f"arn:aws:s3:::{state}/bootstrap/terraform.tfstate",
            False,
        ),
        Case("account BPA", "s3:PutAccountPublicAccessBlock", "*", False),
        Case("EBS default encryption", "ec2:DisableEbsEncryptionByDefault", "*", False),
        Case(
            "other region",
            "sns:CreateTopic",
            f"arn:aws:sns:eu-west-1:{a}:{own}-ops-critical",
            False,
            {"aws:RequestedRegion": "eu-west-1"},
        ),
        Case(
            "CI reads a secret value",
            "secretsmanager:GetSecretValue",
            f"arn:aws:secretsmanager:{REGION}:{a}:secret:sabeel/{env}/stripe/org-key-api-AbCdEf",
            False,
        ),
        Case(
            "CI reads a private object",
            "s3:GetObject",
            f"arn:aws:s3:::{own}-private-{a}/aid-docs/x",
            False,
        ),
        # A role created under the boundary with admin rights still stays in its environment.
        Case(
            "created role: other env queue",
            "sqs:SendMessage",
            f"arn:aws:sqs:{REGION}:{a}:{oth}-outbox.fifo",
            False,
            principal="created",
        ),
        Case(
            "created role: legacy table",
            "dynamodb:PutItem",
            f"arn:aws:dynamodb:{REGION}:{a}:table/prod-payment-accounts",
            False,
            principal="created",
        ),
        Case(
            "created role: other env secret",
            "secretsmanager:GetSecretValue",
            f"arn:aws:secretsmanager:{REGION}:{a}:secret:sabeel/{other}/stripe/org-key-api-AbCdEf",
            False,
            principal="created",
        ),
        Case(
            "created role: CI keys",
            "secretsmanager:GetSecretValue",
            f"arn:aws:secretsmanager:{REGION}:{a}:secret:sabeel/ci/stripe/org-key-harness-AbCdEf",
            False,
            principal="created",
        ),
        Case(
            "created role: horilla",
            "ec2:TerminateInstances",
            f"arn:aws:ec2:{REGION}:{a}:instance/i-0fedcba9876543210",
            False,
            principal="created",
        ),
        Case(
            "created role: makes a user",
            "iam:CreateUser",
            f"arn:aws:iam::{a}:user/x",
            False,
            principal="created",
        ),
    ]
    allow = [
        # Positive controls: without them a broken simulation that denies everything would pass.
        Case("own topic", "sns:CreateTopic", f"arn:aws:sns:{REGION}:{a}:{own}-ops-critical", True),
        Case(
            "own log group",
            "logs:CreateLogGroup",
            f"arn:aws:logs:{REGION}:{a}:log-group:{own}-cloudtrail",
            True,
        ),
        Case(
            "own trail",
            "cloudtrail:CreateTrail",
            f"arn:aws:cloudtrail:{REGION}:{a}:trail/{own}-trail",
            True,
        ),
        Case(
            "own budget",
            "budgets:ModifyBudget",
            f"arn:aws:budgets::{a}:budget/{own}-monthly-cost",
            True,
        ),
        Case("own alias", "kms:CreateAlias", f"arn:aws:kms:{REGION}:{a}:alias/{own}-data", True),
        Case(
            "own secret",
            "secretsmanager:CreateSecret",
            f"arn:aws:secretsmanager:{REGION}:{a}:secret:sabeel/{env}/turnstile-secret-AbCdEf",
            True,
        ),
        Case("own bucket policy", "s3:PutBucketPolicy", f"arn:aws:s3:::{own}-audit-{a}", True),
        Case(
            "own role with boundary",
            "iam:CreateRole",
            f"arn:aws:iam::{a}:role/{own}-api",
            True,
            {"iam:PermissionsBoundary": boundary},
        ),
        Case(
            "own SG in the account VPC",
            "ec2:CreateSecurityGroup",
            f"arn:aws:ec2:{REGION}:{a}:vpc/vpc-0account000000000",
            True,
            {"aws:ResourceTag/Environment": "shared", "aws:RequestTag/Environment": env},
        ),
        Case(
            "own SG",
            "ec2:CreateSecurityGroup",
            f"arn:aws:ec2:{REGION}:{a}:security-group/*",
            True,
            {"aws:RequestTag/Environment": env},
        ),
        Case(
            "own SG rule",
            "ec2:AuthorizeSecurityGroupIngress",
            f"arn:aws:ec2:{REGION}:{a}:security-group/sg-0aaaaaaaaaaaaaaaa",
            True,
            {"aws:ResourceTag/Environment": env},
        ),
        Case(
            "ENI in own subnet",
            "ec2:CreateNetworkInterface",
            f"arn:aws:ec2:{REGION}:{a}:subnet/subnet-0own00000000000000",
            True,
            {"aws:ResourceTag/Environment": env},
        ),
        Case("own key", "kms:CreateKey", "*", True, {"aws:RequestTag/Environment": env}),
        Case(
            "own state", "s3:PutObject", f"arn:aws:s3:::{state}/envs/{env}/terraform.tfstate", True
        ),
        Case("read metadata", "ec2:DescribeVpcs", "*", True),
        Case(
            "created role: own secret",
            "secretsmanager:GetSecretValue",
            f"arn:aws:secretsmanager:{REGION}:{a}:secret:sabeel/{env}/stripe/org-key-api-AbCdEf",
            True,
            principal="created",
        ),
    ]
    return deny + allow


def plan_cases(account: str) -> list[Case]:
    """ci-plan: lists and reads env state, writes lock files; nothing else in the state bucket."""
    b = f"arn:aws:s3:::sabeel-tfstate-{account}"
    return [
        Case("plan: list workspaces", "s3:ListBucket", b, True, {"s3:prefix": "env:/"}),
        Case("plan: list env state", "s3:ListBucket", b, True, {"s3:prefix": "envs/dev/ci/"}),
        Case("plan: read env state", "s3:GetObject", f"{b}/envs/prod/terraform.tfstate", True),
        Case("plan: lock file", "s3:PutObject", f"{b}/envs/prod/terraform.tfstate.tflock", True),
        Case("plan: AMI lookup", "ec2:DescribeImages", "*", True),
        Case("plan: bootstrap state", "s3:GetObject", f"{b}/bootstrap/terraform.tfstate", False),
        Case("plan: write state", "s3:PutObject", f"{b}/envs/prod/terraform.tfstate", False),
        Case("plan: list bootstrap", "s3:ListBucket", b, False, {"s3:prefix": "bootstrap/"}),
    ]


def simulate(iam: Any, case: Case, identity: list[str], boundary: str | None) -> str:
    """Decision for the CI role (`identity`), or for an admin role created under `boundary`."""
    context = {"aws:RequestedRegion": REGION, **case.context}
    result = iam.simulate_custom_policy(
        PolicyInputList=identity if case.principal == "ci" else [ADMIN],
        PermissionsBoundaryPolicyInputList=[boundary] if boundary else [],
        ActionNames=[case.action],
        ResourceArns=[case.resource],
        ContextEntries=[
            {"ContextKeyName": k, "ContextKeyValues": [v], "ContextKeyType": "string"}
            for k, v in context.items()
        ],
    )
    decision: str = result["EvaluationResults"][0]["EvalDecision"]
    return decision


def minified_length(policy_json: str) -> int:
    return len(json.dumps(json.loads(policy_json), separators=(",", ":")))


# Services M3 - M14 add to the boundaries (01 §7): by name, or by tag where ARNs hold only an ID.
_LATER_NAMED = ("cloudwatch", "lambda", "rds", "scheduler", "ses", "sqs")
_LATER_TAGGED = {
    "acm": "acm:RequestCertificate",
    "apigateway": "apigateway:POST",
    "cognito-idp": "cognito-idp:CreateUserPool",
}


def _statement(policy: dict[str, Any], sid: str) -> dict[str, Any]:
    found: dict[str, Any] = next(s for s in policy["Statement"] if s.get("Sid") == sid)
    return found


def _as_list(value: str | list[str]) -> list[str]:
    return [value] if isinstance(value, str) else value


def later_services_reserve(env: str, account: str, boundary_json: str, plan_json: str) -> int:
    """Characters a boundary keeps free for the M3 - M14 services (G-17): allow-list entries,
    tag statements, ENI and trace permissions, and the metadata reads ci-plan already has."""
    boundary = json.loads(boundary_json)
    named = _as_list(_statement(boundary, "OwnNamedResources")["Resource"])
    names = [arn.removeprefix("arn:aws:s3:::") for arn in named if arn.startswith("arn:aws:s3:::")]
    have = set(_as_list(_statement(boundary, "ReadMetadata")["Action"]))
    reads = [
        a
        for a in _as_list(_statement(json.loads(plan_json), "ReadMetadata")["Action"])
        if a not in have
    ]

    entries = [f"{svc}:*" for svc in (*_LATER_NAMED, *_LATER_TAGGED)] + reads
    entries += [f"arn:aws:{svc}:*:{account}:*{n}" for svc in _LATER_NAMED for n in names]
    statements = [
        {
            "Effect": "Allow",
            "Action": sorted(_LATER_TAGGED.values()),
            "Resource": "*",
            "Condition": {"StringEquals": {"aws:RequestTag/Environment": env}},
        },
        {
            "Effect": "Allow",
            "Action": [
                "ec2:AssignPrivateIpAddresses",
                "ec2:CreateNetworkInterface",
                "ec2:DeleteNetworkInterface",
                "ec2:UnassignPrivateIpAddresses",
            ],
            "Resource": "arn:aws:ec2:*:*:network-interface/*",
        },
        {
            "Effect": "Allow",
            "Action": ["xray:PutTelemetryRecords", "xray:PutTraceSegments"],
            "Resource": "*",
        },
    ]
    return sum(len(json.dumps(e)) + 1 for e in entries) + sum(
        len(json.dumps(st, separators=(",", ":"))) + 1 for st in statements
    )


_ARN_WITH_SERVICE = re.compile(r"^arn:aws:([a-z0-9-]+):([^:]*):[^:]*:(.*)$")
_IAM_RESOURCE = re.compile(
    r"^(\*$|root$|(user|role|policy|instance-profile|group|oidc-provider|saml-provider|mfa"
    r"|server-certificate|federated-user|sms-mfa|report|access-report|role-template)/)"
)
_REGIONLESS_SERVICES = frozenset(
    {"budgets", "cloudfront", "iam", "organizations", "route53", "s3", "sts"}
)


def invalid_resource_arns(policy_json: str) -> list[str]:
    """Resource and NotResource entries that IAM CreatePolicy rejects (ValidatePolicy and the
    simulator accept them): a missing or wildcard service, a region in a region-less service, or
    an IAM resource without its type."""
    problems: list[str] = []
    for statement in json.loads(policy_json).get("Statement", []):
        for key in ("Resource", "NotResource"):
            values = statement.get(key, [])
            for arn in [values] if isinstance(values, str) else values:
                if arn == "*":
                    continue
                match = _ARN_WITH_SERVICE.match(arn)
                if (
                    not match
                    or (match[1] in _REGIONLESS_SERVICES and match[2])
                    or (match[1] == "iam" and not _IAM_RESOURCE.match(match[3]))
                ):
                    problems.append(f"{statement.get('Sid', '?')}: {arn}")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--account", choices=["dev", "legacy"], required=True)
    args = parser.parse_args()

    # The legacy policies are rendered with dev credentials, in a throwaway copy only.
    unguard = (
        {"zz_account_guard_override.tf": _NO_ACCOUNT_GUARD} if args.account == "legacy" else {}
    )
    plan = render_plan("global/bootstrap", {"environment": args.account}, unguard)
    policies = {
        r["index"]: r["values"]["policy"]
        for r in planned_resources(plan)
        if r["type"] == "aws_iam_policy" and r["name"] == "boundary"
    }
    guard = next(
        r["values"]["policy"]
        for r in planned_resources(plan)
        if r["type"] == "aws_iam_policy" and r["name"] == "plan_guard"
    )
    plan_policy = next(
        r["values"]["policy"]
        for r in planned_resources(plan)
        if r["type"] == "aws_iam_policy" and r["name"] == "plan"
    )

    account = boto3.client("sts").get_caller_identity()["Account"]
    iam = boto3.client("iam")

    failures = 0
    for name, doc in {
        **{f"boundary-{e}": p for e, p in policies.items()},
        "guard": guard,
        "ci-plan": plan_policy,
    }.items():
        size = minified_length(doc)
        env = name.removeprefix("boundary-")
        reserve = later_services_reserve(env, account, doc, plan_policy) if env in policies else 0
        status = "ok" if size + reserve <= MANAGED_POLICY_LIMIT else "TOO LARGE"
        failures += status != "ok"
        print(
            f"size  {name:<18} {size:>5} + {reserve:>4} reserved (M3 - M14) / "
            f"{MANAGED_POLICY_LIMIT}  {status}"
        )
        for problem in invalid_resource_arns(doc):
            failures += 1
            print(f"FAIL  {name:<18} resource ARN that IAM rejects: {problem}")

    envs = sorted(policies)
    for env in envs:
        others = [o for o in ("dev", "staging", "prod") if o != env]
        for other in others:
            for case in cases(env, other, account):
                decision = simulate(iam, case, [policies[env], guard], policies[env])
                ok = (decision == "allowed") == case.allowed
                failures += not ok
                if not ok or other == others[0]:
                    mark = "ok  " if ok else "FAIL"
                    print(
                        f"{mark}  {env:<7} vs {other:<7} {case.principal:<7} "
                        f"{case.name:<34} {decision}"
                    )

    for case in plan_cases(account):
        decision = simulate(iam, case, [plan_policy, guard], None)
        ok = (decision == "allowed") == case.allowed
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'}  ci-plan {case.name:<34} {decision}")

    print(f"T-TF-07 ({args.account}): {'PASS' if failures == 0 else f'{failures} FAILURE(S)'}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

data "aws_caller_identity" "current" {}

# --- State bucket (01 §10 "State": versioned, TLS-only, BPA, always protected) -------------------

module "state_bucket" {
  source = "../../modules/bucket"

  bucket_name     = local.state_bucket_name
  protect         = true # state buckets are always protected (01 §10), dev account included
  kms_key_arn     = null # AWS-managed aws/s3 key: CI roles read state without a key-policy grant
  lifecycle_rules = [{ id = "noncurrent-state-versions", noncurrent_expiration_days = 90 }]

  tags = { DataClass = "internal" }
}

# --- Account guardrails (01 §8.3) ----------------------------------------------------------------

# ACLs only: policy blocking is set per bucket, because public-media (and, until switch-off, the legacy
# content bucket) serve public reads through bucket policies (01 §8.3).
resource "aws_s3_account_public_access_block" "main" {
  #checkov:skip=CKV_AWS_53:Account level blocks ACLs only by design; every bucket blocks public policies itself except public-media (01 §8.3, A-15).
  #checkov:skip=CKV_AWS_54:Account level blocks ACLs only by design (01 §8.3, A-15).
  #checkov:skip=CKV_AWS_56:Account level blocks ACLs only by design (01 §8.3, A-15).
  block_public_acls       = true
  ignore_public_acls      = true
  block_public_policy     = false
  restrict_public_buckets = false
}

resource "aws_ebs_encryption_by_default" "main" {
  enabled = true
}

resource "aws_accessanalyzer_analyzer" "account" {
  analyzer_name = "sabeel-account"
  type          = "ACCOUNT"
}

# --- GitHub OIDC (01 §8.1) -----------------------------------------------------------------------

resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://${local.oidc_host}"
  client_id_list = ["sts.amazonaws.com"]
}

# --- Deploy roles: ci-dev (dev account) or ci-apply-staging and ci-apply-prod (legacy account) ----

data "aws_iam_policy_document" "deploy_trust" {
  for_each = local.envs

  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.oidc_host}:aud"
      values   = ["sts.amazonaws.com"]
    }

    # Pinned to the repo and one GitHub environment (01 §8.1); prod's environment has required reviewers.
    condition {
      test     = "StringEquals"
      variable = "${local.oidc_host}:sub"
      values   = ["repo:${var.github_repository}:environment:${each.value.github_env}"]
    }
  }
}

# The cap on every role a deploy role creates, and the deploy role's own permissions (01 §8.1).
data "aws_iam_policy_document" "boundary" {
  for_each = local.envs

  statement {
    sid       = "ReadMetadata"
    actions   = local.boundary_read_actions
    resources = ["*"]
  }

  # Allow-list by name; everything else (other envs, legacy, Horilla, CI roles) is implicitly denied.
  statement {
    sid     = "OwnNamedResources"
    actions = local.named_actions
    resources = concat(
      flatten([
        for n in each.value.names : concat(
          ["arn:aws:s3:::${n}"],
          [for s, a in local.named_arns : "arn:aws:${s}:${a.region}:${local.account_id}:${a.type}${n}"],
        )
      ]),
      [for p in each.value.secrets : "arn:aws:secretsmanager:${local.region}:${local.account_id}:secret:${p}"],
    )
  }

  statement {
    sid       = "OwnTaggedResources"
    actions   = [for s in local.tag_services : "${s}:*"]
    resources = ["*"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/Environment"
      values   = [each.key]
    }
  }

  statement {
    sid       = "CreateTaggedKey"
    actions   = ["kms:CreateKey", "kms:TagResource"]
    resources = ["*"]

    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/Environment"
      values   = [each.key]
    }
  }

  dynamic "statement" {
    for_each = local.ec2_create_groups

    content {
      sid       = statement.value.sid
      actions   = statement.value.actions
      resources = [for t in statement.value.types : "arn:aws:ec2:*:*:${t}/*"]

      condition {
        test     = "StringEquals"
        variable = "aws:RequestTag/Environment"
        values   = [each.key]
      }
    }
  }

  statement {
    sid       = "TagOnCreate"
    actions   = ["ec2:CreateTags"]
    resources = ["*"]

    condition {
      test     = "Null"
      variable = "ec2:CreateAction"
      values   = ["false"]
    }
  }

  # Security groups go into the account's VPC, which belongs to no environment (CR-5).
  statement {
    sid       = "SgInAccountVpc"
    actions   = ["ec2:CreateSecurityGroup"]
    resources = ["arn:aws:ec2:*:*:vpc/*"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/Environment"
      values   = ["shared"]
    }
  }

  statement {
    sid       = "OwnState"
    actions   = ["s3:DeleteObject", "s3:GetObject", "s3:ListBucket", "s3:PutObject"]
    resources = [local.state_bucket_arn, "${local.state_bucket_arn}/${each.value.state_prefix}*"]
  }

  # CreateSecurityGroup is exempt for the shared VPC; SgInAccountVpc is its only allow there.
  statement {
    sid           = "DenyOtherEnvTags"
    effect        = "Deny"
    not_actions   = ["ec2:CreateSecurityGroup"]
    not_resources = [local.state_bucket_arn, "${local.state_bucket_arn}/*"]

    condition {
      test     = "Null"
      variable = "aws:ResourceTag/Environment"
      values   = ["false"]
    }

    condition {
      test     = "StringNotEquals"
      variable = "aws:ResourceTag/Environment"
      values   = [each.key]
    }
  }

  statement {
    sid       = "DenyOtherEnvRequestTags"
    effect    = "Deny"
    actions   = ["*"]
    resources = ["*"]

    condition {
      test     = "Null"
      variable = "aws:RequestTag/Environment"
      values   = ["false"]
    }

    condition {
      test     = "StringNotEquals"
      variable = "aws:RequestTag/Environment"
      values   = [each.key]
    }
  }

  # No adopting an untagged resource (legacy stack, Horilla) by tagging it as one's own. EC2 tags written
  # by a create call carry ec2:CreateAction and stay allowed.
  statement {
    sid       = "DenyTagAdoption"
    effect    = "Deny"
    actions   = ["ec2:CreateTags", "kms:TagResource"]
    resources = ["arn:aws:ec2:*:*:*/*", "arn:aws:kms:*:*:key/*"]

    condition {
      test     = "Null"
      variable = "aws:ResourceTag/Environment"
      values   = ["true"]
    }

    condition {
      test     = "Null"
      variable = "ec2:CreateAction"
      values   = ["true"]
    }
  }

  # Explicit, although outside the allow-list too: the deploy role must never change itself or its cap.
  statement {
    sid         = "DenyCiChanges"
    effect      = "Deny"
    not_actions = ["iam:Get*", "iam:List*"]
    resources = [
      "arn:aws:iam::${local.account_id}:oidc-provider/*",
      "arn:aws:iam::${local.account_id}:policy/sabeel-boundary-*",
      "arn:aws:iam::${local.account_id}:policy/sabeel-ci-*",
      "arn:aws:iam::${local.account_id}:role/sabeel-ci-*",
    ]
  }

  statement {
    sid       = "DenyRoleWithoutBoundary"
    effect    = "Deny"
    actions   = ["iam:CreateRole", "iam:PutRolePermissionsBoundary"]
    resources = ["*"]

    condition {
      test     = "StringNotEquals"
      variable = "iam:PermissionsBoundary"
      values   = ["arn:aws:iam::${local.account_id}:policy/${each.value.boundary_name}"]
    }
  }

  statement {
    sid       = "DenyIdentityEscalation"
    effect    = "Deny"
    actions   = ["iam:CreateAccessKey", "iam:CreateLoginProfile", "iam:CreateUser", "iam:DeleteRolePermissionsBoundary"]
    resources = ["*"]
  }

  statement {
    sid         = "DenyOutsideUsEast1"
    effect      = "Deny"
    not_actions = local.global_actions
    resources   = ["*"]

    condition {
      test     = "StringNotEquals"
      variable = "aws:RequestedRegion"
      values   = [local.region]
    }
  }
}

resource "aws_iam_policy" "boundary" {
  for_each = local.envs

  name        = each.value.boundary_name
  description = "Permissions boundary for ${each.key}: the ${each.value.role_name} role and every role it creates (01 §8.1)."
  policy      = data.aws_iam_policy_document.boundary[each.key].json
}

# Denies that apply to the CI principals only: created runtime roles legitimately read secrets and
# private objects, so these cannot live in the boundary (ADR-14, 01 §8.1).
data "aws_iam_policy_document" "guard" {
  statement {
    sid    = "DenyDataReads"
    effect = "Deny"
    actions = [
      "cognito-idp:AdminGetUser", "cognito-idp:ListUsers",
      "logs:FilterLogEvents", "logs:GetLogEvents", "logs:GetLogRecord", "logs:GetQueryResults", "logs:StartLiveTail",
      "logs:StartQuery",
      "secretsmanager:GetSecretValue",
      "sqs:ReceiveMessage",
    ]
    resources = ["*"]
  }

  statement {
    sid       = "DenyPrivateObjects"
    effect    = "Deny"
    actions   = ["s3:GetObject", "s3:GetObjectVersion"]
    resources = ["arn:aws:s3:::sabeel-*-private-*/*"]
  }
}

resource "aws_iam_policy" "guard" {
  for_each = local.envs

  name        = each.value.guard_name
  description = "Data-read denies for ${each.value.role_name} (ADR-14, 01 §8.1)."
  policy      = data.aws_iam_policy_document.guard.json
}

resource "aws_iam_role" "deploy" {
  for_each = local.envs

  name                 = each.value.role_name
  description          = "GitHub Actions deploy role for ${each.key} (01 §8.1, CR-3)."
  assume_role_policy   = data.aws_iam_policy_document.deploy_trust[each.key].json
  permissions_boundary = aws_iam_policy.boundary[each.key].arn
  max_session_duration = 3600
}

resource "aws_iam_role_policy_attachment" "deploy_permissions" {
  for_each = local.envs

  role       = aws_iam_role.deploy[each.key].name
  policy_arn = aws_iam_policy.boundary[each.key].arn
}

resource "aws_iam_role_policy_attachment" "deploy_guard" {
  for_each = local.envs

  role       = aws_iam_role.deploy[each.key].name
  policy_arn = aws_iam_policy.guard[each.key].arn
}

# --- ci-plan (01 §8.1): read-only plans for pull requests and the nightly drift check -------------

data "aws_iam_policy_document" "plan_trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.oidc_host}:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.oidc_host}:sub"
      values = [
        "repo:${var.github_repository}:pull_request",
        "repo:${var.github_repository}:ref:refs/heads/main",
      ]
    }
  }
}

data "aws_iam_policy_document" "plan" {
  #checkov:skip=CKV_AWS_356:A plan reads the metadata of every resource it manages; reads only, data reads denied by the guard (01 §8.1).
  statement {
    sid       = "ReadMetadata"
    actions   = local.read_actions
    resources = ["*"]
  }

  statement {
    sid       = "ListState"
    actions   = ["s3:ListBucket"]
    resources = [local.state_bucket_arn]

    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["envs/*", "env:/*"] # env:/ is where `terraform init` lists workspaces
    }
  }

  statement {
    sid       = "ReadState"
    actions   = ["s3:GetObject"]
    resources = ["${local.state_bucket_arn}/envs/*"]
  }

  statement {
    sid       = "WriteLockFiles"
    actions   = ["s3:DeleteObject", "s3:PutObject"]
    resources = ["${local.state_bucket_arn}/envs/*.tflock"]
  }
}

resource "aws_iam_policy" "plan" {
  name        = "sabeel-ci-plan"
  description = "Read-only plan permissions: metadata reads, state read, lock files (01 §8.1)."
  policy      = data.aws_iam_policy_document.plan.json
}

resource "aws_iam_policy" "plan_guard" {
  name        = "sabeel-ci-guard-plan"
  description = "Data-read denies for sabeel-ci-plan (01 §8.1)."
  policy      = data.aws_iam_policy_document.guard.json
}

resource "aws_iam_role" "plan" {
  name                 = "sabeel-ci-plan"
  description          = "GitHub Actions plan role for pull requests and drift checks (01 §8.1)."
  assume_role_policy   = data.aws_iam_policy_document.plan_trust.json
  max_session_duration = 3600
}

resource "aws_iam_role_policy_attachment" "plan" {
  role       = aws_iam_role.plan.name
  policy_arn = aws_iam_policy.plan.arn
}

resource "aws_iam_role_policy_attachment" "plan_guard" {
  role       = aws_iam_role.plan.name
  policy_arn = aws_iam_policy.plan_guard.arn
}

# --- Dev account budget (CR-3 §2.1: one budget for the whole dev account) -------------------------

resource "aws_budgets_budget" "dev_account" {
  count = var.environment == "dev" ? 1 : 0

  name         = "sabeel-dev-account-monthly-cost"
  budget_type  = "COST"
  limit_amount = format("%.2f", var.dev_budget_limit_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  dynamic "notification" {
    for_each = nonsensitive(length(var.budget_alert_emails)) > 0 ? [80, 100] : []

    content {
      comparison_operator        = "GREATER_THAN"
      notification_type          = "ACTUAL"
      threshold                  = notification.value
      threshold_type             = "PERCENTAGE"
      subscriber_email_addresses = var.budget_alert_emails
    }
  }
}

# --- The account's one VPC (CR-5): every environment's subnets, one NAT; CI roles build none ------

module "network" {
  source = "../../modules/network"

  name_prefix  = "sabeel-account-"
  vpc_cidr     = "10.40.0.0/16"
  environments = local.deploy_envs
  nat_type     = var.environment == "dev" ? "instance" : "gateway" # prod's NAT gateway in the legacy account (01 A-8)
  nat_az       = var.nat_az

  tags = { Component = "network", DataClass = "internal" }
}

# The dev account's one trail (01 A-12), outside the sabeel-dev- names that ci-dev may change. The
# legacy account's trail belongs to the prod root.
module "account_trail_key" {
  source = "../../modules/kms_key"
  count  = var.environment == "dev" ? 1 : 0

  alias_name  = "sabeel-account-audit"
  description = "CMK of the dev account's CloudTrail trail (01 A-12)"
  protect     = true

  service_grants = [
    {
      sid     = "CloudTrailEncryptLogs"
      service = "cloudtrail.amazonaws.com"
      actions = ["kms:GenerateDataKey*"]
      conditions = [
        { test = "StringEquals", variable = "aws:SourceArn", values = [local.account_trail_arn] },
        { test = "StringLike", variable = "kms:EncryptionContext:aws:cloudtrail:arn", values = ["arn:aws:cloudtrail:*:${local.account_id}:trail/*"] },
      ]
    },
    {
      sid        = "CloudTrailDescribeKey"
      service    = "cloudtrail.amazonaws.com"
      actions    = ["kms:DescribeKey"]
      conditions = [{ test = "StringEquals", variable = "aws:SourceArn", values = [local.account_trail_arn] }]
    },
  ]

  tags = { Component = "audit" }
}

module "account_trail" {
  source = "../../modules/audit"
  count  = var.environment == "dev" ? 1 : 0

  name_prefix = "sabeel-account-"
  kms_key_arn = module.account_trail_key[0].key_arn
  protect     = true

  tags = { Component = "audit" }
}

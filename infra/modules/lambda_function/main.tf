# One function of the one zip (06 B-1): python3.14 arm64, its own role, log group, live alias and,
# inside the VPC, its own security group (01 §3, §7, §8.1).
data "aws_caller_identity" "current" {}

data "aws_region" "current" {}

resource "aws_cloudwatch_log_group" "main" {
  #checkov:skip=CKV_AWS_158:Log groups use the service-owned key, not a CMK (01 A-10).
  #checkov:skip=CKV_AWS_338:Retention is at most 30 days by design to bound PII retention (01 A-17).
  name              = "/aws/lambda/${local.function_name}"
  retention_in_days = var.log_retention_days
  tags              = var.tags
}

data "aws_iam_policy_document" "assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }
  }
}

resource "aws_iam_role" "main" {
  name               = local.function_name
  description        = "Execution role of ${local.function_name} (01 §8.1)"
  assume_role_policy = data.aws_iam_policy_document.assume.json
  tags               = var.tags
}

# What the runtime needs before the function exists: its log group, X-Ray, and the VPC ENIs.
data "aws_iam_policy_document" "base" {
  statement {
    sid       = "OwnLogGroup"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.main.arn}:*"]
  }

  dynamic "statement" {
    for_each = var.tracing ? [1] : []

    content {
      sid       = "XRay"
      actions   = ["xray:PutTraceSegments", "xray:PutTelemetryRecords"]
      resources = ["*"]
    }
  }

  dynamic "statement" {
    for_each = var.vpc == null ? [] : [1]

    content {
      sid       = "LambdaManagesEnis"
      actions   = local.eni_actions
      resources = ["*"]
    }
  }

  # Lambda uses the ENI permissions; the function's own code may not (Lambda security best practice).
  dynamic "statement" {
    for_each = var.vpc == null ? [] : [1]

    content {
      sid       = "CodeMayNotManageEnis"
      effect    = "Deny"
      actions   = concat(local.eni_actions, ["ec2:DetachNetworkInterface"])
      resources = ["*"]

      condition {
        test     = "ArnEquals"
        variable = "lambda:SourceFunctionArn"
        values   = [local.function_arn]
      }
    }
  }
}

resource "aws_iam_role_policy" "base" {
  name   = "runtime"
  role   = aws_iam_role.main.id
  policy = data.aws_iam_policy_document.base.json
}

data "aws_iam_policy_document" "extra" {
  count = length(var.policy_statements) > 0 ? 1 : 0

  dynamic "statement" {
    for_each = var.policy_statements

    content {
      sid       = statement.value.sid
      actions   = statement.value.actions
      resources = statement.value.resources
    }
  }
}

# Separate from base, and the function does not wait for it: a statement may name a resource that
# needs the function first (the auth-triggers role reads its own user pool, which names the alias).
resource "aws_iam_role_policy" "extra" {
  count = length(var.policy_statements) > 0 ? 1 : 0

  name   = "access"
  role   = aws_iam_role.main.id
  policy = data.aws_iam_policy_document.extra[0].json
}

# sg-<function> (01 §3): no ingress; egress HTTPS anywhere (AWS APIs, Stripe through the NAT) and
# PostgreSQL to sg-db only.
resource "aws_security_group" "main" {
  count = var.vpc == null ? 0 : 1

  name        = "${local.function_name}-sg"
  description = "sg-${var.name}: no ingress; HTTPS out and PostgreSQL to sg-db" # EC2 accepts ASCII only
  vpc_id      = var.vpc.vpc_id
  tags        = merge(var.tags, { Name = "${local.function_name}-sg" })
}

resource "aws_vpc_security_group_egress_rule" "https" {
  count = var.vpc == null ? 0 : 1

  security_group_id = aws_security_group.main[0].id
  description       = "HTTPS to AWS APIs and Stripe through the NAT"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  cidr_ipv4         = "0.0.0.0/0"
  tags              = var.tags
}

resource "aws_vpc_security_group_egress_rule" "postgres" {
  count = var.vpc == null ? 0 : 1

  security_group_id            = aws_security_group.main[0].id
  description                  = "PostgreSQL to sg-db"
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
  referenced_security_group_id = var.vpc.db_security_group_id
  tags                         = var.tags
}

resource "aws_lambda_function" "main" {
  #checkov:skip=CKV_AWS_116:Invoked synchronously (API Gateway, Cognito, CI) or by SQS, whose queues carry the DLQs (01 §4).
  #checkov:skip=CKV_AWS_117:auth-triggers stays outside the VPC by design (01 §3); the others pass vpc.
  #checkov:skip=CKV_AWS_115:Reserved concurrency is a variable: set outside dev (01 A-9); dev stacks reserve none (CR-3 §2.4).
  #checkov:skip=CKV_AWS_173:Environment variables hold names and ARNs only, never secrets (ADR-14); the AWS-managed key suffices.
  #checkov:skip=CKV_AWS_272:No code signing: CI builds the one zip and checks its sha256 (06 B-1, ADR-09).
  #checkov:skip=CKV_AWS_50:X-Ray is a variable: on for api, worker and jobs (01 A-17).
  function_name = local.function_name
  description   = var.description
  role          = aws_iam_role.main.arn
  handler       = var.handler
  runtime       = "python3.14"
  architectures = ["arm64"]
  memory_size   = var.memory_size
  timeout       = var.timeout
  publish       = true

  s3_bucket        = var.package.s3_bucket
  s3_key           = var.package.s3_key
  source_code_hash = var.package.source_code_hash

  reserved_concurrent_executions = var.reserved_concurrency == null ? -1 : var.reserved_concurrency

  dynamic "environment" {
    for_each = length(var.environment_variables) > 0 ? [1] : []

    content {
      variables = var.environment_variables
    }
  }

  dynamic "vpc_config" {
    for_each = var.vpc == null ? [] : [1]

    content {
      subnet_ids         = var.vpc.subnet_ids
      security_group_ids = [aws_security_group.main[0].id]
    }
  }

  dynamic "snap_start" {
    for_each = var.snap_start ? [1] : []

    content {
      apply_on = "PublishedVersions"
    }
  }

  tracing_config {
    mode = var.tracing ? "Active" : "PassThrough"
  }

  logging_config {
    log_format = "Text" # Powertools already writes one JSON object per line
    log_group  = aws_cloudwatch_log_group.main.name
  }

  tags = var.tags

  depends_on = [aws_iam_role_policy.base]
}

# Two aliases because ignore_changes cannot take a variable: in a dev stack Terraform moves live to
# each new version; in staging and prod CI moves it after migrate (01 §10).
resource "aws_lambda_alias" "terraform" {
  count = var.alias_managed_by == "terraform" ? 1 : 0

  name             = "live"
  description      = "Follows the version Terraform publishes (dev stack)"
  function_name    = aws_lambda_function.main.function_name
  function_version = aws_lambda_function.main.version
}

resource "aws_lambda_alias" "ci" {
  count = var.alias_managed_by == "ci" ? 1 : 0

  name             = "live"
  description      = "Moved by CI after migrate (01 §10)"
  function_name    = aws_lambda_function.main.function_name
  function_version = aws_lambda_function.main.version

  lifecycle {
    ignore_changes = [function_version]
  }
}

# T-TF-01 (lambda_function): python3.14 arm64 from the one zip, own role and log group, live alias
# (ignored by Terraform when CI moves it), VPC functions with their own SG and no ingress (01 §3, §7, §10).
mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = {
      account_id = "111122223333"
    }
  }

  mock_data "aws_region" {
    defaults = {
      region = "us-east-1"
    }
  }

  mock_data "aws_iam_policy_document" {
    defaults = {
      json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}"
    }
  }

  mock_resource "aws_security_group" {
    override_during = plan
    defaults = {
      id = "sg-0a0a0a0a0a0a0a0a0"
    }
  }

  mock_resource "aws_cloudwatch_log_group" {
    override_during = plan
    defaults = {
      arn = "arn:aws:logs:us-east-1:111122223333:log-group:/aws/lambda/sabeel-prod-api"
    }
  }
}

variables {
  name_prefix          = "sabeel-prod-"
  name                 = "api"
  description          = "HTTP API"
  handler              = "app.entrypoints.api.handler"
  memory_size          = 1024
  timeout              = 20
  log_retention_days   = 30
  alias_managed_by     = "ci"
  tracing              = true
  snap_start           = true
  reserved_concurrency = 40

  package = {
    s3_bucket        = "sabeel-prod-artifacts-111122223333"
    s3_key           = "lambda/abc.zip"
    source_code_hash = "c2hhMjU2"
  }

  environment_variables = { SABEEL_ENVIRONMENT = "prod", SABEEL_DB_USER = "app_api" }

  vpc = {
    vpc_id               = "vpc-0123456789abcdef0"
    subnet_ids           = ["subnet-0aaaaaaaaaaaaaaaa", "subnet-0bbbbbbbbbbbbbbbb"]
    db_security_group_id = "sg-0dbdbdbdbdbdbdbdb"
  }

  policy_statements = [
    {
      sid       = "ConnectAsAppApi"
      actions   = ["rds-db:connect"]
      resources = ["arn:aws:rds-db:us-east-1:111122223333:dbuser:db-ABC/app_api"]
    },
  ]

  tags = { Component = "api", DataClass = "pii-minor" }
}

run "prod_api_is_arm64_vpc_snapstart_with_ci_alias" {
  command = plan

  assert {
    condition = alltrue([
      aws_lambda_function.main.function_name == "sabeel-prod-api",
      aws_lambda_function.main.runtime == "python3.14",
      aws_lambda_function.main.architectures == tolist(["arm64"]),
      aws_lambda_function.main.handler == "app.entrypoints.api.handler",
      aws_lambda_function.main.publish,
      aws_lambda_function.main.memory_size == 1024,
      aws_lambda_function.main.timeout == 20,
    ])
    error_message = "python3.14 on arm64, published, with the given handler, memory and timeout (01 §7)."
  }

  assert {
    condition = alltrue([
      aws_lambda_function.main.s3_bucket == var.package.s3_bucket,
      aws_lambda_function.main.s3_key == var.package.s3_key,
      aws_lambda_function.main.source_code_hash == var.package.source_code_hash,
    ])
    error_message = "The code is the one zip in the artifacts bucket (06 B-1)."
  }

  assert {
    condition = alltrue([
      aws_lambda_function.main.reserved_concurrent_executions == 40,
      aws_lambda_function.main.snap_start[0].apply_on == "PublishedVersions",
      aws_lambda_function.main.tracing_config[0].mode == "Active",
    ])
    error_message = "Reserved concurrency, SnapStart and X-Ray as asked (01 A-9, A-17, ADR-01)."
  }

  assert {
    condition     = length(aws_lambda_alias.ci) == 1 && length(aws_lambda_alias.terraform) == 0 && aws_lambda_alias.ci[0].name == "live"
    error_message = "alias_managed_by = ci selects the alias whose version Terraform ignores (01 §10)."
  }

  assert {
    condition = alltrue([
      aws_cloudwatch_log_group.main.name == "/aws/lambda/sabeel-prod-api",
      aws_cloudwatch_log_group.main.retention_in_days == 30,
      aws_lambda_function.main.logging_config[0].log_group == "/aws/lambda/sabeel-prod-api",
    ])
    error_message = "The function logs to its own log group with a retention (01 A-17)."
  }

  assert {
    condition = alltrue([
      length(aws_security_group.main) == 1,
      aws_lambda_function.main.vpc_config[0].subnet_ids == toset(var.vpc.subnet_ids),
      aws_vpc_security_group_egress_rule.https[0].from_port == 443,
      aws_vpc_security_group_egress_rule.https[0].to_port == 443,
      aws_vpc_security_group_egress_rule.postgres[0].from_port == 5432,
      aws_vpc_security_group_egress_rule.postgres[0].referenced_security_group_id == var.vpc.db_security_group_id,
    ])
    error_message = "A VPC function has its own SG: HTTPS out and 5432 to sg-db only (01 §3)."
  }

  assert {
    condition     = length(aws_iam_role_policy.extra) == 1 && aws_iam_role.main.name == "sabeel-prod-api"
    error_message = "The function has its own role, with the extra statements in their own policy (01 §8.1)."
  }

  assert {
    condition     = output.security_group_id == "sg-0a0a0a0a0a0a0a0a0"
    error_message = "security_group_id is the function's SG, for sg-db's ingress rules."
  }
}

run "dev_trigger_function_outside_vpc_with_terraform_alias" {
  command = plan

  variables {
    name_prefix          = "sabeel-dev-alice-"
    name                 = "auth-triggers"
    handler              = "app.entrypoints.auth_triggers.handler"
    memory_size          = 256
    timeout              = 5
    log_retention_days   = 3
    alias_managed_by     = "terraform"
    tracing              = false
    snap_start           = false
    reserved_concurrency = null
    vpc                  = null
    policy_statements    = []
  }

  assert {
    condition = alltrue([
      length(aws_security_group.main) == 0,
      length(aws_lambda_function.main.vpc_config) == 0,
      length(aws_lambda_function.main.snap_start) == 0,
      aws_lambda_function.main.reserved_concurrent_executions == -1,
      aws_lambda_function.main.tracing_config[0].mode == "PassThrough",
    ])
    error_message = "A dev trigger function: no VPC, no SnapStart, no reserved concurrency (CR-3 §2.1)."
  }

  assert {
    condition     = length(aws_lambda_alias.terraform) == 1 && length(aws_lambda_alias.ci) == 0
    error_message = "alias_managed_by = terraform selects the alias that follows each published version."
  }

  assert {
    condition     = length(aws_iam_role_policy.extra) == 0 && output.security_group_id == null
    error_message = "No extra policy without statements; no SG outside the VPC."
  }
}

run "rejects_secret_shaped_environment_value" {
  command = plan

  variables {
    environment_variables = { STRIPE = join("_", ["sk", "test", "0123456789abcdef"]) } # built, so no key-shaped literal
  }

  expect_failures = [var.environment_variables]
}

run "rejects_wildcard_resource" {
  command = plan

  variables {
    policy_statements = [{ sid = "Everything", actions = ["s3:GetObject"], resources = ["*"] }]
  }

  expect_failures = [var.policy_statements]
}

run "rejects_wildcard_action" {
  command = plan

  variables {
    policy_statements = [{ sid = "AllS3", actions = ["s3:*"], resources = ["arn:aws:s3:::b/*"] }]
  }

  expect_failures = [var.policy_statements]
}

run "rejects_single_subnet" {
  command = plan

  variables {
    vpc = {
      vpc_id               = "vpc-0123456789abcdef0"
      subnet_ids           = ["subnet-0aaaaaaaaaaaaaaaa"]
      db_security_group_id = "sg-0dbdbdbdbdbdbdbdb"
    }
  }

  expect_failures = [var.vpc]
}

run "rejects_unknown_function_name" {
  command = plan

  variables {
    name = "admin"
  }

  expect_failures = [var.name]
}

# T-TF-02 (dev root): bounded variables rejected, naming per CR-3 §2.1.
mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = {
      account_id = "111122223333"
      arn        = "arn:aws:iam::111122223333:user/alice"
    }
  }

  mock_data "aws_region" {
    defaults = {
      region = "us-east-1"
    }
  }

  mock_data "aws_vpc" {
    defaults = {
      id = "vpc-0123456789abcdef0"
    }
  }

  mock_data "aws_subnets" {
    defaults = {
      ids = ["subnet-0bbbbbbbbbbbbbbbb", "subnet-0aaaaaaaaaaaaaaaa"]
    }
  }

  mock_data "aws_iam_session_context" {
    defaults = {
      issuer_arn = "arn:aws:iam::111122223333:user/alice"
    }
  }

  mock_data "aws_iam_policy_document" {
    defaults = {
      json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}"
    }
  }

  mock_data "aws_ami" {
    defaults = {
      id = "ami-0123456789abcdef0"
    }
  }

  mock_resource "aws_budgets_budget" {
    override_during = plan
    defaults = {
      arn = "arn:aws:budgets::111122223333:budget/sabeel"
    }
  }
}

variables {
  name       = "alice"
  expires_at = "2026-12-05T20:00:00Z"
  lambda_zip = "tests/fake_lambda.zip.txt"
}

run "dev_stack_names_and_secrets" {
  command = plan

  assert {
    condition     = output.name_prefix == "sabeel-dev-alice-"
    error_message = "Dev stack names are sabeel-dev-<name>- (CR-3 §2.1)."
  }

  assert {
    condition = output.secret_names == {
      "stripe/event-destination-signing-secret" = "sabeel/dev/alice/stripe/event-destination-signing-secret"
      "stripe/org-key-api"                      = "sabeel/dev/alice/stripe/org-key-api"
      "stripe/org-key-worker"                   = "sabeel/dev/alice/stripe/org-key-worker"
      "turnstile-secret"                        = "sabeel/dev/alice/turnstile-secret"
    }
    error_message = "The ADR-14 secrets exist, empty, under sabeel/dev/<name>/."
  }

  assert {
    condition     = output.vpc_id == "vpc-0123456789abcdef0" && output.private_subnet_ids == tolist(["subnet-0aaaaaaaaaaaaaaaa", "subnet-0bbbbbbbbbbbbbbbb"])
    error_message = "The root uses the account VPC and its environment's subnets, and builds no network (CR-5)."
  }
}

run "dev_database_is_small_disposable_and_isolated" {
  command = plan

  assert {
    condition     = output.database.identifier == "sabeel-dev-alice-db"
    error_message = "The dev stack's instance is sabeel-dev-<name>-db (CR-3 §2.1)."
  }

  assert {
    condition     = tolist(local.deployer_arns) == tolist(["arn:aws:iam::111122223333:user/alice", "arn:aws:iam::111122223333:role/sabeel-ci-dev"])
    error_message = "The developer who applies and the preview role may create RDS grants on the data key (M1-12)."
  }

  assert {
    condition = alltrue([
      for g in local.rds_usage_grants :
      tolist(g.actions) == tolist(["kms:CreateGrant"]) && tolist(g.via_services) == tolist(["rds.us-east-1.amazonaws.com"])
    ])
    error_message = "The deployers' only key use is CreateGrant through RDS."
  }
}

run "dev_functions_and_api_follow_cr3" {
  command = plan

  assert {
    condition = output.functions == {
      api           = "sabeel-dev-alice-api"
      migrate       = "sabeel-dev-alice-migrate"
      auth_triggers = "sabeel-dev-alice-auth-triggers"
    }
    error_message = "The M3 functions are sabeel-dev-<name>-api, -migrate and -auth-triggers."
  }

  assert {
    condition     = local.dev_lambda == { alias_managed_by = "terraform", log_retention_days = 3 }
    error_message = "Dev functions: Terraform moves the alias, logs kept 3 days (CR-3 §2.1); no SnapStart or reserved concurrency is passed."
  }

  assert {
    condition     = local.db_environment.SABEEL_ENVIRONMENT == "dev" && !contains(keys(local.db_environment), "SABEEL_DB_PASSWORD")
    error_message = "Dev functions run as environment dev with IAM auth: no password in the environment (ADR-14)."
  }
}

run "rejects_unofficial_zip" {
  command = plan

  variables {
    lambda_zip = "../../../dist/sabeel-lambda-UNOFFICIAL-amd64.zip"
  }

  expect_failures = [var.lambda_zip]
}

run "rejects_environment_other_than_dev" {
  command = plan

  variables {
    environment = "prod"
  }

  expect_failures = [var.environment]
}

run "rejects_unknown_environment" {
  command = plan

  variables {
    environment = "qa"
  }

  expect_failures = [var.environment]
}

run "rejects_name_with_digits" {
  command = plan

  variables {
    name = "alice2"
  }

  expect_failures = [var.name]
}

run "rejects_name_too_long" {
  command = plan

  variables {
    name = "abcdefghijklm"
  }

  expect_failures = [var.name]
}

run "rejects_name_too_short" {
  command = plan

  variables {
    name = "a"
  }

  expect_failures = [var.name]
}

run "rejects_expiry_without_utc" {
  command = plan

  variables {
    expires_at = "2026-12-05 20:00"
  }

  expect_failures = [var.expires_at]
}

run "rejects_reserved_tftest_name" {
  command = plan

  variables {
    name = "tftest"
  }

  expect_failures = [var.name]
}

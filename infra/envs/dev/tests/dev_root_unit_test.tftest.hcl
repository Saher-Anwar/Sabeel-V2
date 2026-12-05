# T-TF-02 (dev root): bounded variables rejected, naming per CR-3 §2.1.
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

  mock_data "aws_ami" {
    defaults = {
      id = "ami-0123456789abcdef0"
    }
  }

  mock_resource "aws_cloudtrail" {
    override_during = plan
    defaults = {
      arn = "arn:aws:cloudtrail:us-east-1:111122223333:trail/sabeel-trail"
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
    condition     = output.trail_arn != null
    error_message = "A dev stack has its own trail, so the audit module is exercised (CR-3)."
  }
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

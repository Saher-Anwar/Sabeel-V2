# T-TF-01 (kms_key): single-Region CMK, annual rotation, protect flag, no wildcard grants.
mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = {
      account_id = "111122223333"
    }
  }

  mock_data "aws_partition" {
    defaults = {
      partition = "aws"
    }
  }

  # Mocked data sources return random strings; resources that validate JSON need a real document.
  mock_data "aws_iam_policy_document" {
    defaults = {
      json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}"
    }
  }
}

variables {
  alias_name  = "sabeel-prod-data"
  description = "data CMK"
  protect     = true
  tags        = { Component = "data", DataClass = "pii-minor" }
}

run "protected_key_is_single_region_and_rotated" {
  command = plan

  assert {
    condition     = length(aws_kms_key.protected) == 1 && length(aws_kms_key.unprotected) == 0
    error_message = "protect = true must select the prevent_destroy key only."
  }

  assert {
    condition     = aws_kms_key.protected[0].multi_region == false
    error_message = "The key must be single-Region (08 P2-23, T-NFR-10)."
  }

  assert {
    condition     = aws_kms_key.protected[0].enable_key_rotation && aws_kms_key.protected[0].rotation_period_in_days == 365
    error_message = "Annual rotation is required (01 A-10)."
  }

  assert {
    condition     = aws_kms_alias.main.name == "alias/sabeel-prod-data"
    error_message = "Alias must be alias/sabeel-<env>-data."
  }

  assert {
    condition     = aws_kms_key.protected[0].tags["DataClass"] == "pii-minor"
    error_message = "Tags must be passed through."
  }
}

run "dev_key_is_unprotected_with_short_window" {
  command = plan

  variables {
    alias_name              = "sabeel-dev-alice-data"
    protect                 = false
    deletion_window_in_days = 7
  }

  assert {
    condition     = length(aws_kms_key.protected) == 0 && length(aws_kms_key.unprotected) == 1
    error_message = "protect = false must select the disposable key."
  }

  assert {
    condition     = aws_kms_key.unprotected[0].deletion_window_in_days == 7
    error_message = "Dev keys use a 7-day deletion window (CR-3 §2.1)."
  }
}

run "rejects_wildcard_usage_grant" {
  command = plan

  variables {
    usage_grants = [{ sid = "Bad", principal_arns = ["arn:aws:iam::111122223333:role/x"], actions = ["kms:*"] }]
  }

  expect_failures = [var.usage_grants]
}

run "rejects_alias_outside_naming" {
  command = plan

  variables {
    alias_name = "legacy-key"
  }

  expect_failures = [var.alias_name]
}

run "rejects_deletion_window_out_of_range" {
  command = plan

  variables {
    deletion_window_in_days = 3
  }

  expect_failures = [var.deletion_window_in_days]
}

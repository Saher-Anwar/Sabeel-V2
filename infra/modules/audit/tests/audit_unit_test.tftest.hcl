# T-TF-01 (audit): multi-Region trail with log-file validation and the CMK, S3 data events only on the
# given private buckets, audit bucket kept 400 days.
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

  mock_resource "aws_cloudwatch_log_group" {
    defaults = {
      arn = "arn:aws:logs:us-east-1:111122223333:log-group:sabeel-prod-cloudtrail"
    }
  }

  mock_resource "aws_iam_role" {
    defaults = {
      arn = "arn:aws:iam::111122223333:role/sabeel-prod-cloudtrail-logs"
    }
  }

  mock_resource "aws_s3_bucket" {
    defaults = {
      arn = "arn:aws:s3:::sabeel-prod-audit-111122223333"
      id  = "sabeel-prod-audit-111122223333"
    }
  }
}

variables {
  name_prefix = "sabeel-prod-"
  kms_key_arn = "arn:aws:kms:us-east-1:111122223333:key/00000000-0000-0000-0000-000000000000"
  protect     = true
  tags        = { Component = "audit" }
}

run "trail_is_multi_region_validated_and_encrypted" {
  command = plan

  assert {
    condition     = aws_cloudtrail.main.name == "sabeel-prod-trail"
    error_message = "Trail name is sabeel-<env>-trail."
  }

  assert {
    condition = (
      aws_cloudtrail.main.is_multi_region_trail &&
      aws_cloudtrail.main.include_global_service_events &&
      aws_cloudtrail.main.enable_log_file_validation
    )
    error_message = "Multi-Region trail with global events and log-file validation (01 A-12)."
  }

  assert {
    condition     = aws_cloudtrail.main.kms_key_id == var.kms_key_arn
    error_message = "The trail is encrypted with the data CMK (01 §8.3)."
  }

  assert {
    condition     = length(aws_cloudtrail.main.advanced_event_selector) == 1
    error_message = "Without private buckets, only management events are recorded."
  }

  assert {
    condition     = aws_cloudwatch_log_group.trail.retention_in_days == 30
    error_message = "CloudWatch Logs copy kept 30 days (01 A-17)."
  }
}

run "trail_writes_to_the_audit_bucket" {
  command = plan

  assert {
    condition     = aws_cloudtrail.main.s3_bucket_name == "sabeel-prod-audit-111122223333"
    error_message = "The trail writes to sabeel-<env>-audit-<account>."
  }
}

run "data_events_on_private_buckets" {
  command = plan

  variables {
    data_event_bucket_arns = ["arn:aws:s3:::sabeel-prod-private-111122223333", "arn:aws:s3:::sabeel-staging-private-111122223333"]
  }

  assert {
    condition     = length(aws_cloudtrail.main.advanced_event_selector) == 2
    error_message = "A second selector records S3 data events."
  }

  assert {
    condition = anytrue([
      for sel in aws_cloudtrail.main.advanced_event_selector : anytrue([
        for f in sel.field_selector : f.field == "resources.ARN" &&
        toset(f.starts_with) == toset(["arn:aws:s3:::sabeel-prod-private-111122223333/", "arn:aws:s3:::sabeel-staging-private-111122223333/"])
      ])
    ])
    error_message = "Data events are limited to objects in the given buckets."
  }
}

run "boundary_applied_to_role" {
  command = plan

  variables {
    permissions_boundary_arn = "arn:aws:iam::111122223333:policy/sabeel-boundary-prod"
  }

  assert {
    condition     = aws_iam_role.trail_logs.permissions_boundary == "arn:aws:iam::111122223333:policy/sabeel-boundary-prod"
    error_message = "Roles carry the environment boundary (01 §8.1)."
  }
}

run "rejects_object_arn_for_data_events" {
  command = plan

  variables {
    data_event_bucket_arns = ["arn:aws:s3:::sabeel-prod-private-111122223333/aid-docs"]
  }

  expect_failures = [var.data_event_bucket_arns]
}

run "rejects_long_log_retention" {
  command = plan

  variables {
    log_retention_days = 400
  }

  expect_failures = [var.log_retention_days]
}

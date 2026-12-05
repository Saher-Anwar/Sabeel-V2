# T-TF-01 (bucket): Block Public Access, encryption, TLS-only policy, versioning, lifecycle, protect flag.
mock_provider "aws" {
  mock_resource "aws_s3_bucket" {
    defaults = {
      arn = "arn:aws:s3:::sabeel-prod-audit-111122223333"
    }
  }

  mock_data "aws_iam_policy_document" {
    defaults = {
      json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}"
    }
  }
}

variables {
  bucket_name = "sabeel-prod-audit-111122223333"
  kms_key_arn = "arn:aws:kms:us-east-1:111122223333:key/00000000-0000-0000-0000-000000000000"
  protect     = true
  tags        = { Component = "audit", DataClass = "internal" }
}

run "protected_bucket_is_locked_down" {
  command = plan

  assert {
    condition     = length(aws_s3_bucket.protected) == 1 && length(aws_s3_bucket.unprotected) == 0
    error_message = "protect = true must select the prevent_destroy bucket only."
  }

  assert {
    condition     = aws_s3_bucket.protected[0].force_destroy == false
    error_message = "A protected bucket must never be force-destroyed."
  }

  assert {
    condition = alltrue([
      aws_s3_bucket_public_access_block.main.block_public_acls,
      aws_s3_bucket_public_access_block.main.block_public_policy,
      aws_s3_bucket_public_access_block.main.ignore_public_acls,
      aws_s3_bucket_public_access_block.main.restrict_public_buckets,
    ])
    error_message = "All four Block Public Access settings must be on."
  }

  assert {
    condition     = one(aws_s3_bucket_ownership_controls.main.rule).object_ownership == "BucketOwnerEnforced"
    error_message = "ACLs must be disabled (BucketOwnerEnforced)."
  }

  assert {
    condition = alltrue([
      for r in aws_s3_bucket_server_side_encryption_configuration.main.rule :
      one(r.apply_server_side_encryption_by_default).sse_algorithm == "aws:kms" &&
      one(r.apply_server_side_encryption_by_default).kms_master_key_id == var.kms_key_arn &&
      r.bucket_key_enabled
    ])
    error_message = "SSE-KMS with the given CMK and a bucket key is required."
  }

  assert {
    condition     = one(aws_s3_bucket_versioning.main.versioning_configuration).status == "Enabled"
    error_message = "Versioning must be enabled."
  }

  assert {
    condition = anytrue([
      for r in aws_s3_bucket_lifecycle_configuration.main.rule :
      r.id == "abort-incomplete-multipart-uploads" && one(r.abort_incomplete_multipart_upload).days_after_initiation == 7
    ])
    error_message = "Incomplete multipart uploads are aborted after 7 days."
  }

  assert {
    condition     = aws_s3_bucket.protected[0].tags["Component"] == "audit"
    error_message = "Tags must be passed through."
  }
}

run "tls_only_statement_present" {
  command = plan

  # The policy document is mocked, so check the statement that builds it.
  assert {
    condition = anytrue([
      for s in data.aws_iam_policy_document.main.statement :
      s.sid == "DenyInsecureTransport" && s.effect == "Deny" &&
      anytrue([for c in s.condition : c.variable == "aws:SecureTransport" && contains(c.values, "false")])
    ])
    error_message = "The bucket policy must deny aws:SecureTransport = false."
  }
}

run "dev_bucket_is_disposable" {
  command = plan

  variables {
    bucket_name = "sabeel-dev-alice-audit-111122223333"
    protect     = false
  }

  assert {
    condition     = length(aws_s3_bucket.unprotected) == 1 && aws_s3_bucket.unprotected[0].force_destroy
    error_message = "A dev bucket must be destroyable with its objects."
  }
}

run "lifecycle_expiration_applied" {
  command = plan

  variables {
    lifecycle_rules = [{ id = "retain-400-days", expiration_days = 400, noncurrent_expiration_days = 30 }]
  }

  assert {
    condition     = one([for r in aws_s3_bucket_lifecycle_configuration.main.rule : one(r.expiration).days if r.id == "retain-400-days"]) == 400
    error_message = "Expiration days must be applied."
  }
}

run "sse_s3_has_no_key" {
  command = plan

  variables {
    sse_algorithm = "AES256"
    kms_key_arn   = null
  }

  assert {
    condition = alltrue([
      for r in aws_s3_bucket_server_side_encryption_configuration.main.rule :
      one(r.apply_server_side_encryption_by_default).sse_algorithm == "AES256" && !r.bucket_key_enabled
    ])
    error_message = "SSE-S3 must use AES256 without a bucket key."
  }
}

run "rejects_bad_name" {
  command = plan

  variables {
    bucket_name = "Legacy_Bucket"
  }

  expect_failures = [var.bucket_name]
}

run "rejects_bad_algorithm" {
  command = plan

  variables {
    sse_algorithm = "aws:kms:dsse"
  }

  expect_failures = [var.sse_algorithm]
}

run "rejects_empty_lifecycle" {
  command = plan

  variables {
    lifecycle_rules = []
  }

  expect_failures = [var.lifecycle_rules]
}

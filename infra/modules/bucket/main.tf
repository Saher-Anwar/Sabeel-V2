# Two resources because prevent_destroy cannot take a variable (01 §10 "Data protection", CR-3).
# Keep both blocks identical apart from force_destroy and the lifecycle.
#
# Checks skipped for every bucket made by this module, with the design decision behind each:
resource "aws_s3_bucket" "protected" {
  #checkov:skip=CKV_AWS_144:No cross-Region replication: us-east-1 only, owner decision 08 P2-23 (01 A-13, AR-5).
  #checkov:skip=CKV2_AWS_62:No S3 event notifications: nothing consumes bucket events (01 §4).
  #checkov:skip=CKV_AWS_18:No server access logs: CloudTrail S3 data events cover the private buckets (01 A-12); a log bucket per bucket would need its own log bucket.
  count = var.protect ? 1 : 0

  bucket        = var.bucket_name
  force_destroy = false
  tags          = var.tags

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket" "unprotected" {
  #checkov:skip=CKV_AWS_144:No cross-Region replication: us-east-1 only, owner decision 08 P2-23 (01 A-13, AR-5).
  #checkov:skip=CKV2_AWS_62:No S3 event notifications: nothing consumes bucket events (01 §4).
  #checkov:skip=CKV_AWS_18:No server access logs: CloudTrail S3 data events cover the private buckets (01 A-12); a log bucket per bucket would need its own log bucket.
  count = var.protect ? 0 : 1

  bucket        = var.bucket_name
  force_destroy = true # dev stacks only: disposable, synthetic data (CR-3 §2.1)
  tags          = var.tags
}

resource "aws_s3_bucket_ownership_controls" "main" {
  bucket = var.protect ? aws_s3_bucket.protected[0].id : aws_s3_bucket.unprotected[0].id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_public_access_block" "main" {
  bucket = var.protect ? aws_s3_bucket.protected[0].id : aws_s3_bucket.unprotected[0].id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "main" {
  bucket = var.protect ? aws_s3_bucket.protected[0].id : aws_s3_bucket.unprotected[0].id

  rule {
    bucket_key_enabled = var.sse_algorithm == "aws:kms"

    apply_server_side_encryption_by_default {
      sse_algorithm     = var.sse_algorithm
      kms_master_key_id = var.sse_algorithm == "aws:kms" ? var.kms_key_arn : null
    }
  }
}

resource "aws_s3_bucket_versioning" "main" {
  bucket = var.protect ? aws_s3_bucket.protected[0].id : aws_s3_bucket.unprotected[0].id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "main" {
  bucket = var.protect ? aws_s3_bucket.protected[0].id : aws_s3_bucket.unprotected[0].id

  rule {
    id     = "abort-incomplete-multipart-uploads"
    status = "Enabled"

    filter {}

    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }

  dynamic "rule" {
    for_each = var.lifecycle_rules

    content {
      id     = rule.value.id
      status = "Enabled"

      filter {
        prefix = rule.value.prefix
      }

      abort_incomplete_multipart_upload {
        days_after_initiation = 7
      }

      dynamic "expiration" {
        for_each = rule.value.expiration_days == null ? [] : [rule.value.expiration_days]

        content {
          days = expiration.value
        }
      }

      dynamic "noncurrent_version_expiration" {
        for_each = rule.value.noncurrent_expiration_days == null ? [] : [rule.value.noncurrent_expiration_days]

        content {
          noncurrent_days = noncurrent_version_expiration.value
        }
      }
    }
  }

  depends_on = [aws_s3_bucket_versioning.main]
}

data "aws_iam_policy_document" "main" {
  source_policy_documents = var.policy_documents

  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [local.bucket.arn, "${local.bucket.arn}/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "main" {
  bucket = var.protect ? aws_s3_bucket.protected[0].id : aws_s3_bucket.unprotected[0].id
  policy = data.aws_iam_policy_document.main.json

  depends_on = [aws_s3_bucket_public_access_block.main]
}

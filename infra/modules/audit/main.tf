data "aws_caller_identity" "current" {}

data "aws_region" "current" {}

# --- Audit bucket (01 §7: CloudTrail, 400-day lifecycle, data CMK) -------------------------------

data "aws_iam_policy_document" "cloudtrail_write" {
  statement {
    sid       = "CloudTrailAclCheck"
    actions   = ["s3:GetBucketAcl"]
    resources = [local.bucket_arn]

    principals {
      type        = "Service"
      identifiers = ["cloudtrail.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceArn"
      values   = [local.trail_arn]
    }
  }

  statement {
    sid       = "CloudTrailWrite"
    actions   = ["s3:PutObject"]
    resources = ["${local.bucket_arn}/AWSLogs/${local.account_id}/*"]

    principals {
      type        = "Service"
      identifiers = ["cloudtrail.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "s3:x-amz-acl"
      values   = ["bucket-owner-full-control"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceArn"
      values   = [local.trail_arn]
    }
  }
}

module "bucket" {
  source = "../bucket"

  bucket_name      = local.bucket_name
  kms_key_arn      = var.kms_key_arn
  protect          = var.protect
  policy_documents = [data.aws_iam_policy_document.cloudtrail_write.json]
  lifecycle_rules = [{
    id                         = "retain-${var.s3_retention_days}-days"
    expiration_days            = var.s3_retention_days
    noncurrent_expiration_days = 30
  }]

  tags = merge(var.tags, { DataClass = "internal" })
}

# --- CloudWatch Logs copy (30 d) for the secret-access metric filter (04 §2.4, §2.5) --------------

resource "aws_cloudwatch_log_group" "trail" {
  #checkov:skip=CKV_AWS_158:Log groups use the service-owned key, not a CMK (01 A-10).
  #checkov:skip=CKV_AWS_338:The CloudWatch copy is kept 30 days by design (01 A-17); S3 keeps the trail 400 days.
  name              = "${var.name_prefix}cloudtrail"
  retention_in_days = var.log_retention_days

  tags = var.tags
}

data "aws_iam_policy_document" "trail_logs_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["cloudtrail.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceArn"
      values   = [local.trail_arn]
    }
  }
}

resource "aws_iam_role" "trail_logs" {
  name                 = "${var.name_prefix}cloudtrail-logs"
  assume_role_policy   = data.aws_iam_policy_document.trail_logs_trust.json
  permissions_boundary = var.permissions_boundary_arn

  tags = var.tags
}

data "aws_iam_policy_document" "trail_logs" {
  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.trail.arn}:log-stream:*"]
  }
}

resource "aws_iam_role_policy" "trail_logs" {
  name   = "write-trail-logs"
  role   = aws_iam_role.trail_logs.id
  policy = data.aws_iam_policy_document.trail_logs.json
}

# --- Trail (01 A-12): multi-Region, log-file validation, management events + S3 data events ------

resource "aws_cloudtrail" "main" {
  #checkov:skip=CKV_AWS_252:No SNS notification per log file: nothing consumes it; alerting runs on the CloudWatch Logs copy (04 §2.4).
  name                          = local.trail_name
  s3_bucket_name                = local.bucket_name # ordered by depends_on below
  kms_key_id                    = var.kms_key_arn
  is_multi_region_trail         = true
  include_global_service_events = true
  enable_log_file_validation    = true
  cloud_watch_logs_group_arn    = "${aws_cloudwatch_log_group.trail.arn}:*"
  cloud_watch_logs_role_arn     = aws_iam_role.trail_logs.arn

  advanced_event_selector {
    name = "Management events"

    field_selector {
      field  = "eventCategory"
      equals = ["Management"]
    }
  }

  dynamic "advanced_event_selector" {
    for_each = length(var.data_event_bucket_arns) > 0 ? [1] : []

    content {
      name = "S3 data events on the private buckets"

      field_selector {
        field  = "eventCategory"
        equals = ["Data"]
      }

      field_selector {
        field  = "resources.type"
        equals = ["AWS::S3::Object"]
      }

      field_selector {
        field       = "resources.ARN"
        starts_with = [for a in var.data_event_bucket_arns : "${a}/"]
      }
    }
  }

  tags = var.tags

  depends_on = [module.bucket, aws_iam_role_policy.trail_logs]
}

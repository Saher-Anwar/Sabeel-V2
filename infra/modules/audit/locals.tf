locals {
  account_id  = data.aws_caller_identity.current.account_id
  region      = data.aws_region.current.region
  trail_name  = "${var.name_prefix}trail"
  trail_arn   = "arn:aws:cloudtrail:${local.region}:${local.account_id}:trail/${local.trail_name}"
  bucket_name = "${var.name_prefix}audit-${local.account_id}"
  bucket_arn  = "arn:aws:s3:::${local.bucket_name}"
}

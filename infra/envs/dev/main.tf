# A dev stack (CR-3 §2.1): the staging shape with smaller, disposable settings. M1 holds the data-free
# foundation of 01 §10; later milestones add the database, queues, functions and the API.
data "aws_caller_identity" "current" {}

module "data_key" {
  source = "../../modules/kms_key"

  alias_name              = "${local.name_prefix}data"
  description             = "Data CMK of dev stack ${var.name}: audit bucket, trail and SNS topics (01 A-10)"
  protect                 = false
  deletion_window_in_days = 7

  service_grants = [
    {
      sid     = "CloudTrailEncryptLogs"
      service = "cloudtrail.amazonaws.com"
      actions = ["kms:GenerateDataKey*"]
      conditions = [
        { test = "StringEquals", variable = "aws:SourceArn", values = [local.trail_arn] },
        { test = "StringLike", variable = "kms:EncryptionContext:aws:cloudtrail:arn", values = ["arn:aws:cloudtrail:*:${local.account_id}:trail/*"] },
      ]
    },
    {
      sid        = "CloudTrailDescribeKey"
      service    = "cloudtrail.amazonaws.com"
      actions    = ["kms:DescribeKey"]
      conditions = [{ test = "StringEquals", variable = "aws:SourceArn", values = [local.trail_arn] }]
    },
    {
      sid     = "CloudWatchAlarmsToEncryptedTopics"
      service = "cloudwatch.amazonaws.com"
      actions = ["kms:Decrypt", "kms:GenerateDataKey*"]
    },
  ]

  tags = { Component = "data", DataClass = "pii-minor" }
}

module "network" {
  source = "../../modules/network"

  name_prefix              = local.name_prefix
  vpc_cidr                 = var.vpc_cidr
  nat_type                 = "instance"
  flow_log_retention_days  = 3
  permissions_boundary_arn = local.boundary_arn

  tags = { Component = "network", DataClass = "internal" }
}

module "secrets" {
  source = "../../modules/secrets"

  name_prefix             = local.secret_prefix
  secrets                 = local.secrets
  recovery_window_in_days = 0 # disposable stack: delete at once so a new stack can reuse the names

  tags = { Component = "data", DataClass = "secret" }
}

module "observability" {
  source = "../../modules/observability"

  name_prefix = local.name_prefix
  kms_key_arn = module.data_key.key_arn
  budget      = null # one budget for the whole dev account, in its bootstrap (CR-3 §2.1)

  tags = { Component = "ops", DataClass = "internal" }
}

module "audit" {
  source = "../../modules/audit"

  name_prefix              = local.name_prefix
  kms_key_arn              = module.data_key.key_arn
  protect                  = false
  log_retention_days       = 3
  permissions_boundary_arn = local.boundary_arn

  tags = { Component = "audit" }
}

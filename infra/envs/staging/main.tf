# Staging and prod (01 §10): the same files, differences only in terraform.tfvars. Changed by CI only
# (CR-3 §2.2). M1 holds the data-free foundation; later milestones add the rest of 01 §10.
data "aws_caller_identity" "current" {}

module "data_key" {
  source = "../../modules/kms_key"

  alias_name     = "${local.name_prefix}data"
  description    = "Data CMK of ${var.environment}: RDS, private and audit buckets, SNS topics (01 A-10)"
  protect        = true
  service_grants = concat(var.create_account_trail ? local.cloudtrail_grants : [], local.topic_grants)

  tags = { Component = "data", DataClass = "pii-minor" }
}

module "network" {
  source = "../../modules/network"

  name_prefix              = local.name_prefix
  vpc_cidr                 = var.vpc_cidr
  nat_type                 = var.nat_type
  nat_az                   = var.nat_az
  flow_log_retention_days  = var.flow_log_retention_days
  permissions_boundary_arn = local.boundary_arn

  tags = { Component = "network", DataClass = "internal" }
}

module "secrets" {
  source = "../../modules/secrets"

  name_prefix = local.secret_prefix
  secrets     = local.secrets

  tags = { Component = "data", DataClass = "secret" }
}

module "observability" {
  source = "../../modules/observability"

  name_prefix  = local.name_prefix
  kms_key_arn  = module.data_key.key_arn
  alarm_emails = var.alarm_emails
  budget       = { limit_usd = var.budget_limit_usd, environment_tag = var.environment }

  tags = { Component = "ops", DataClass = "internal" }
}

# One trail for the whole legacy account (01 A-12), owned by the prod root.
module "audit" {
  source = "../../modules/audit"
  count  = var.create_account_trail ? 1 : 0

  name_prefix              = local.name_prefix
  kms_key_arn              = module.data_key.key_arn
  protect                  = true
  permissions_boundary_arn = local.boundary_arn

  tags = { Component = "audit" }
}

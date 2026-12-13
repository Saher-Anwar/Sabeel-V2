# Staging and prod (01 §10): the same files, differences only in terraform.tfvars. Changed by CI only
# (CR-3 §2.2). M1 holds the foundation and M2 the database; later milestones add the rest of 01 §10.
data "aws_caller_identity" "current" {}

module "data_key" {
  source = "../../modules/kms_key"

  alias_name     = "${local.name_prefix}data"
  description    = "Data CMK of ${var.environment}: RDS, private and audit buckets, SNS topics (01 A-10)"
  protect        = true
  service_grants = concat(var.create_account_trail ? local.cloudtrail_grants : [], local.topic_grants)
  usage_grants   = local.rds_usage_grants

  tags = { Component = "data", DataClass = "pii-minor" }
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

# RDS PostgreSQL 18 (ADR-05): class and Multi-AZ from terraform.tfvars, 14-day PITR, protected (01 §10).
module "database" {
  source = "../../modules/database"

  name_prefix           = local.name_prefix
  vpc_id                = data.aws_vpc.account.id
  subnet_ids            = sort(data.aws_subnets.isolated.ids)
  kms_key_arn           = module.data_key.key_arn
  instance_class        = var.db_instance_class
  multi_az              = var.db_multi_az
  backup_retention_days = 14
  protect               = true

  tags = { Component = "data", DataClass = "pii-minor" }
}

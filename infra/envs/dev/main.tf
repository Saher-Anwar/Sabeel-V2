# A dev stack (CR-3 §2.1): the staging shape with smaller, disposable settings, in the account VPC (CR-5).
# M1 holds the foundation of 01 §10, M2 the database and M3 the functions and the API (functions.tf);
# later milestones add queues, buckets and schedules.
data "aws_caller_identity" "current" {}

# Whoever applies the stack: a developer's IAM user or role (an assumed role resolves to the role).
data "aws_iam_session_context" "current" {
  arn = data.aws_caller_identity.current.arn
}

module "data_key" {
  source = "../../modules/kms_key"

  alias_name              = "${local.name_prefix}data"
  description             = "Data CMK of dev stack ${var.name}: RDS and SNS topics (01 A-10)"
  protect                 = false
  deletion_window_in_days = 7
  usage_grants            = local.rds_usage_grants

  service_grants = [
    {
      sid     = "CloudWatchAlarmsToEncryptedTopics"
      service = "cloudwatch.amazonaws.com"
      actions = ["kms:Decrypt", "kms:GenerateDataKey*"]
    },
  ]

  tags = { Component = "data", DataClass = "pii-minor" }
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

# No trail here: the dev account has one, in its bootstrap (01 A-12; 5 trails per Region at most).

# RDS PostgreSQL 18, disposable (CR-3 §2.1): t4g.micro, single-AZ, 1-day backups, no deletion protection.
module "database" {
  source = "../../modules/database"

  name_prefix           = local.name_prefix
  vpc_id                = data.aws_vpc.account.id
  subnet_ids            = sort(data.aws_subnets.isolated.ids)
  kms_key_arn           = module.data_key.key_arn
  instance_class        = "db.t4g.micro"
  multi_az              = false
  backup_retention_days = 1
  protect               = false

  client_security_group_ids = {
    api     = module.api.security_group_id
    migrate = module.migrate.security_group_id
  }

  tags = { Component = "data", DataClass = "pii-minor" }
}

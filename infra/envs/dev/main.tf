# A dev stack (CR-3 §2.1): the staging shape with smaller, disposable settings, in the account VPC (CR-5).
# M1 holds the data-free foundation of 01 §10; later milestones add the database, queues, functions and the API.
module "data_key" {
  source = "../../modules/kms_key"

  alias_name              = "${local.name_prefix}data"
  description             = "Data CMK of dev stack ${var.name}: SNS topics (01 A-10)"
  protect                 = false
  deletion_window_in_days = 7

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

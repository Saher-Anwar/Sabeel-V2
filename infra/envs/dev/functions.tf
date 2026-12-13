# M3: the one zip in the stack's artifacts bucket, the api, migrate and auth-triggers functions, the
# Cognito pool and the HTTP API on its execute-api URL (CR-3 §2.1: no custom domain, no SnapStart,
# no reserved concurrency, 3-day logs).
module "artifacts" {
  source = "../../modules/bucket"

  bucket_name     = "${local.name_prefix}artifacts-${local.account_id}"
  protect         = false
  lifecycle_rules = [{ id = "noncurrent-versions", noncurrent_expiration_days = 1 }]

  tags = { Component = "api", DataClass = "internal" }
}

resource "aws_s3_object" "lambda_zip" {
  #checkov:skip=CKV_AWS_186:The artifacts bucket uses the AWS-managed key by design (01 §8.3).
  bucket      = module.artifacts.id
  key         = "lambda/${filesha256(var.lambda_zip)}.zip"
  source      = var.lambda_zip
  source_hash = filemd5(var.lambda_zip)
  tags        = { Component = "api", DataClass = "internal" }
}

module "api" {
  source = "../../modules/lambda_function"

  name_prefix        = local.name_prefix
  name               = "api"
  description        = "HTTP API /v1 (02)"
  handler            = "app.entrypoints.api.handler"
  memory_size        = 1024
  timeout            = 20
  tracing            = true
  alias_managed_by   = local.dev_lambda.alias_managed_by
  log_retention_days = local.dev_lambda.log_retention_days
  package            = local.lambda_package
  vpc                = local.function_vpc

  environment_variables = merge(local.db_environment, { SABEEL_DB_USER = "app_api" })

  policy_statements = [
    {
      sid       = "ConnectAsAppApi"
      actions   = ["rds-db:connect"]
      resources = ["${local.rds_db_user_arn_prefix}/app_api"]
    },
  ]

  tags = { Component = "api", DataClass = "pii-minor" }
}

module "migrate" {
  source = "../../modules/lambda_function"

  name_prefix        = local.name_prefix
  name               = "migrate"
  description        = "Role setup and alembic upgrade head (CR-6 §2.1)"
  handler            = "app.entrypoints.migrate.handler"
  memory_size        = 512
  timeout            = 900
  alias_managed_by   = local.dev_lambda.alias_managed_by
  log_retention_days = local.dev_lambda.log_retention_days
  package            = local.lambda_package
  vpc                = local.function_vpc

  environment_variables = merge(local.db_environment, {
    SABEEL_DB_USER              = "app_migrator"
    SABEEL_DB_MASTER_SECRET_ARN = module.database.master_user_secret_arn
  })

  policy_statements = [
    {
      sid       = "ConnectAsAppMigrator"
      actions   = ["rds-db:connect"]
      resources = ["${local.rds_db_user_arn_prefix}/app_migrator"]
    },
    {
      sid       = "ReadTheMasterSecret"
      actions   = ["secretsmanager:GetSecretValue"]
      resources = [module.database.master_user_secret_arn]
    },
  ]

  tags = { Component = "data", DataClass = "secret" }
}

module "auth_triggers" {
  source = "../../modules/lambda_function"

  name_prefix        = local.name_prefix
  name               = "auth-triggers"
  description        = "Cognito PreSignUp and Pre Token Generation V2_0 (01 §7)"
  handler            = "app.entrypoints.auth_triggers.handler"
  memory_size        = 256
  timeout            = 5
  alias_managed_by   = local.dev_lambda.alias_managed_by
  log_retention_days = local.dev_lambda.log_retention_days
  package            = local.lambda_package

  policy_statements = [
    {
      sid       = "PhoneUniquenessCheck"
      actions   = ["cognito-idp:ListUsers"]
      resources = [module.identity.user_pool_arn]
    },
  ]

  tags = { Component = "api", DataClass = "pii" }
}

module "identity" {
  source = "../../modules/identity"

  name_prefix = local.name_prefix
  protect     = false

  triggers = {
    function_name = module.auth_triggers.function_name
    alias_name    = module.auth_triggers.alias_name
    alias_arn     = module.auth_triggers.alias_arn
  }

  tags = { Component = "api", DataClass = "pii" }
}

module "http_api" {
  source = "../../modules/http_api"

  name_prefix               = local.name_prefix
  jwt_issuer                = module.identity.issuer
  jwt_audience              = [module.identity.client_id]
  access_log_retention_days = local.dev_lambda.log_retention_days

  function = {
    function_name    = module.api.function_name
    alias_name       = module.api.alias_name
    alias_invoke_arn = module.api.alias_invoke_arn
  }

  tags = { Component = "api", DataClass = "internal" }
}

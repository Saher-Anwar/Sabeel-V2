locals {
  account_id    = data.aws_caller_identity.current.account_id
  name_prefix   = "sabeel-dev-${var.name}-"
  secret_prefix = "sabeel/dev/${var.name}/"

  # Who may apply a dev stack: the developer running Terraform and the preview workflow's role (CR-3 §2.1).
  deployer_arns = distinct([
    data.aws_iam_session_context.current.issuer_arn,
    "arn:aws:iam::${local.account_id}:role/sabeel-ci-dev",
  ])

  # Secrets of 01 §8.2 / ADR-14, created empty. Readers are the Lambda roles, which arrive in M3; until
  # then nobody may read them.
  secrets = {
    "stripe/org-key-api"                      = { description = "Restricted Stripe org key, api permissions (ADR-06, ADR-14)" }
    "stripe/org-key-worker"                   = { description = "Restricted Stripe org key, worker permissions (ADR-06, ADR-14)" }
    "stripe/event-destination-signing-secret" = { description = "whsec_ of the Stripe org event destination (ADR-13, ADR-14)" }
    "turnstile-secret"                        = { description = "Cloudflare Turnstile secret key (08 P2-14, ADR-14)" }
  }

  # RDS encrypts with this key through grants it creates for the deployer (M1-12). Only through RDS and
  # only for AWS resources; the deployer never gets Decrypt itself.
  rds_usage_grants = [
    {
      sid            = "DeployersCreateRdsGrants"
      principal_arns = local.deployer_arns
      actions        = ["kms:CreateGrant"]
      via_services   = ["rds.us-east-1.amazonaws.com"]
      conditions     = [{ test = "Bool", variable = "kms:GrantIsForAWSResource", values = ["true"] }]
    },
  ]

  # CR-3 §2.1: no SnapStart and no reserved concurrency (module defaults), Terraform moves the
  # alias, 3-day logs.
  dev_lambda = {
    alias_managed_by   = "terraform"
    log_retention_days = 3
  }

  # The functions that reach RDS: private subnets, and sg-db as the target of their 5432 egress.
  function_vpc = {
    vpc_id               = data.aws_vpc.account.id
    subnet_ids           = sort(data.aws_subnets.private.ids)
    db_security_group_id = module.database.security_group_id
  }

  lambda_package = {
    s3_bucket        = aws_s3_object.lambda_zip.bucket
    s3_key           = aws_s3_object.lambda_zip.key
    source_code_hash = filebase64sha256(var.lambda_zip)
  }

  # Names only, never a secret (ADR-14). Each function adds its own SABEEL_DB_USER.
  db_environment = {
    SABEEL_ENVIRONMENT        = var.environment
    SABEEL_NOTIFICATIONS_MODE = "log"
    SABEEL_DB_HOST            = module.database.address
    SABEEL_DB_PORT            = tostring(module.database.port)
  }

  # rds-db:connect ARNs end in /<database user> (01 §8.1).
  rds_db_user_arn_prefix = "arn:aws:rds-db:us-east-1:${local.account_id}:dbuser:${module.database.resource_id}"
}

locals {
  account_id    = data.aws_caller_identity.current.account_id
  name_prefix   = "sabeel-${var.environment}-"
  secret_prefix = "sabeel/${var.environment}/"
  trail_arn     = "arn:aws:cloudtrail:us-east-1:${local.account_id}:trail/${local.name_prefix}trail"

  # Every role a deploy role creates carries the environment boundary (01 §8.1).
  boundary_arn = "arn:aws:iam::${local.account_id}:policy/sabeel-boundary-${var.environment}"

  # Only CI applies this root (CR-3 §2.2): its deploy role (01 §8.1).
  deployer_arns = ["arn:aws:iam::${local.account_id}:role/sabeel-ci-apply-${var.environment}"]

  # Secrets of 01 §8.2 / ADR-14, created empty. Readers are the Lambda roles, which arrive in M3; until
  # then nobody may read them. The CI org-sandbox keys (sabeel/ci/stripe/*) come with the ci-test role (M7.7).
  secrets = {
    "stripe/org-key-api"                      = { description = "Restricted Stripe org key, api permissions (ADR-06, ADR-14)" }
    "stripe/org-key-worker"                   = { description = "Restricted Stripe org key, worker permissions (ADR-06, ADR-14)" }
    "stripe/event-destination-signing-secret" = { description = "whsec_ of the Stripe org event destination (ADR-13, ADR-14)" }
    "turnstile-secret"                        = { description = "Cloudflare Turnstile secret key (08 P2-14, ADR-14)" }
  }

  cloudtrail_grants = [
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
  ]

  # 04 O-5: CloudWatch alarms and AWS Budgets publish to the CMK-encrypted ops topics.
  topic_grants = [
    {
      sid        = "CloudWatchAlarmsToEncryptedTopics"
      service    = "cloudwatch.amazonaws.com"
      actions    = ["kms:Decrypt", "kms:GenerateDataKey*"]
      conditions = []
    },
    {
      sid        = "BudgetsToEncryptedTopics"
      service    = "budgets.amazonaws.com"
      actions    = ["kms:Decrypt", "kms:GenerateDataKey*"]
      conditions = [{ test = "StringEquals", variable = "aws:SourceAccount", values = [local.account_id] }]
    },
  ]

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
}

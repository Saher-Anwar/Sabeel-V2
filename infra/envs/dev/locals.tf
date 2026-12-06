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
}

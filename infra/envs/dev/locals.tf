locals {
  account_id    = data.aws_caller_identity.current.account_id
  name_prefix   = "sabeel-dev-${var.name}-"
  secret_prefix = "sabeel/dev/${var.name}/"
  trail_arn     = "arn:aws:cloudtrail:us-east-1:${local.account_id}:trail/${local.name_prefix}trail"

  # Every role a deploy role creates carries the environment boundary (01 §8.1); local applies set it too,
  # so the stack stays manageable by ci-dev.
  boundary_arn = "arn:aws:iam::${local.account_id}:policy/sabeel-boundary-${var.environment}"

  # Secrets of 01 §8.2 / ADR-14, created empty. Readers are the Lambda roles, which arrive in M3; until
  # then nobody may read them.
  secrets = {
    "stripe/org-key-api"                      = { description = "Restricted Stripe org key, api permissions (ADR-06, ADR-14)" }
    "stripe/org-key-worker"                   = { description = "Restricted Stripe org key, worker permissions (ADR-06, ADR-14)" }
    "stripe/event-destination-signing-secret" = { description = "whsec_ of the Stripe org event destination (ADR-13, ADR-14)" }
    "turnstile-secret"                        = { description = "Cloudflare Turnstile secret key (08 P2-14, ADR-14)" }
  }
}

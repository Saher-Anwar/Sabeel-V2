provider "aws" {
  region = "us-east-1" # NFR-22, 08 P2-23: the only region

  # environment must match the account: dev only in the dev account, legacy never there.
  allowed_account_ids   = var.environment == "dev" ? ["851725288046"] : null
  forbidden_account_ids = var.environment == "legacy" ? ["851725288046"] : null

  default_tags {
    tags = {
      Project     = "sabeel"
      Environment = "shared" # account-level: not dev, staging or prod, so no CI role's tag rules match it
      Component   = "bootstrap"
      ManagedBy   = "terraform"
      Repository  = var.github_repository
    }
  }
}

provider "aws" {
  region = "us-east-1" # NFR-22, 08 P2-23: the only region

  # The dev account only (CR-3 §2.1). A plan with any other credentials fails before it reads anything.
  allowed_account_ids = ["851725288046"]

  default_tags {
    tags = {
      Project     = "sabeel"
      Environment = var.environment
      ManagedBy   = "terraform"
      Repository  = var.repository
      Owner       = var.name
      ExpiresAt   = var.expires_at
    }
  }
}

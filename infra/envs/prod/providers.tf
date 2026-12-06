provider "aws" {
  region = "us-east-1" # NFR-22, 08 P2-23: the only region

  # The dev account for now (CR-4); when the legacy account takes over, forbid the dev account instead.
  allowed_account_ids = ["851725288046"]

  default_tags {
    tags = {
      Project     = "sabeel"
      Environment = var.environment
      ManagedBy   = "terraform"
      Repository  = var.repository
    }
  }
}

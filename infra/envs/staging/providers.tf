provider "aws" {
  region = "us-east-1" # NFR-22, 08 P2-23: the only region

  # Staging and prod live in the legacy account, whose id is not committed (CLAUDE.md). At least make sure
  # they can never be planned or applied into the dev account.
  forbidden_account_ids = ["851725288046"]

  default_tags {
    tags = {
      Project     = "sabeel"
      Environment = var.environment
      ManagedBy   = "terraform"
      Repository  = var.repository
    }
  }
}

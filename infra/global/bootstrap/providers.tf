provider "aws" {
  region = "us-east-1" # NFR-22, 08 P2-23: the only region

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

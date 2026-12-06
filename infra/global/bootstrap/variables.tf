variable "budget_alert_emails" {
  description = "Dev account only: addresses for the account budget alerts (CR-3 §2.1). Supplied as TF_VAR_budget_alert_emails at apply time, never committed. Empty means the budget has no alerts."
  type        = list(string)
  default     = []
  sensitive   = true
}

variable "dev_budget_limit_usd" {
  description = "Dev account only: monthly budget for the whole dev account (CR-3 §2.1: one budget for the dev account; about $13/month expected for 3 developers, $32 for one stack running 24x7, 08 §1)."
  type        = number
  default     = 40

  validation {
    condition     = var.dev_budget_limit_usd > 0
    error_message = "dev_budget_limit_usd must be positive."
  }
}

variable "environment" {
  description = "Which account this bootstrap is for: dev (the dev account: ci-dev role, CR-3 §2.3) or legacy (the production account that hosts staging and prod: ci-apply-staging and ci-apply-prod, applied once by the owner)."
  type        = string

  validation {
    condition     = contains(["dev", "legacy"], var.environment)
    error_message = "environment must be dev or legacy."
  }
}

variable "nat_az" {
  description = "AZ of the account's single NAT: a or b (NAT-AZ runbook, 01 §9, 08 P2-13)."
  type        = string
  default     = "a"

  validation {
    condition     = contains(["a", "b"], var.nat_az)
    error_message = "nat_az must be a or b."
  }
}

variable "hosts_staging_prod" {
  description = "Dev account only: also create the staging and prod CI roles here, until the legacy account takes them over (CR-4). Set to false when it does."
  type        = bool
  default     = true
}

variable "github_oidc_subject" {
  description = "Subject prefix in this repo's GitHub OIDC tokens. The repo uses immutable subjects: repo:<owner>@<owner id>/<name>@<repo id> (public IDs), so a renamed or re-created repo cannot match."
  type        = string
  default     = "repo:Saher-Anwar@77479135/Sabeel-V2@1484747686"

  validation {
    condition     = can(regex("^repo:[A-Za-z0-9_.-]+@[0-9]+/[A-Za-z0-9_.-]+@[0-9]+$", var.github_oidc_subject))
    error_message = "github_oidc_subject must be repo:<owner>@<owner id>/<name>@<repo id>."
  }
}

variable "github_repository" {
  description = "owner/name of the GitHub repository (CR-3 P3-10), for the Repository tag; the trust policies use github_oidc_subject."
  type        = string
  default     = "Saher-Anwar/Sabeel-V2"

  validation {
    condition     = can(regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", var.github_repository))
    error_message = "github_repository must be owner/name."
  }
}

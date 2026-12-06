variable "alarm_emails" {
  description = "The shared admin address subscribed to ops-critical (08 P2-12). Comes from a GitHub environment secret as TF_VAR_alarm_emails; never committed."
  type        = list(string)
  default     = []
  sensitive   = true
}

variable "budget_limit_usd" {
  description = "Monthly budget of this environment: its share of the AWS credit (01 §7, 08 CR-1). Alerts at 80 % and 100 % (NFR-25)."
  type        = number

  validation {
    condition     = var.budget_limit_usd > 0
    error_message = "budget_limit_usd must be positive."
  }
}

variable "create_account_trail" {
  description = "Whether this root owns the account's one CloudTrail trail (01 A-12, 04 O-7). Staging and prod share the legacy account, so exactly one of them sets it: prod."
  type        = bool
}

variable "db_instance_class" {
  description = "RDS instance class: db.t4g.small in prod, db.t4g.micro in staging (ADR-05)."
  type        = string
}

variable "db_multi_az" {
  description = "RDS standby in the second AZ: prod only (ADR-05)."
  type        = bool
}

variable "environment" {
  description = "Deployment environment: staging or prod (dev stacks use infra/envs/dev)."
  type        = string

  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging or prod."
  }

  validation {
    condition     = var.environment != "dev"
    error_message = "Dev stacks are deployed from infra/envs/dev."
  }
}

variable "repository" {
  description = "Repository tag on every resource (01 §10 Tagging)."
  type        = string
  default     = "Saher-Anwar/Sabeel-V2"
}


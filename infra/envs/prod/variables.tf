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

variable "flow_log_retention_days" {
  description = "Retention of the VPC REJECT flow logs (01 A-17: 30 days)."
  type        = number
  default     = 30

  validation {
    condition     = contains([1, 3, 5, 7, 14, 30], var.flow_log_retention_days)
    error_message = "flow_log_retention_days must be a CloudWatch retention value of at most 30 days."
  }
}

variable "nat_az" {
  description = "AZ of the single NAT: a, or b during an AZ incident (01 §9 runbook, 08 P2-13)."
  type        = string
  default     = "a"

  validation {
    condition     = contains(["a", "b"], var.nat_az)
    error_message = "nat_az must be a or b."
  }
}

variable "nat_type" {
  description = "gateway in prod, instance in staging (01 A-8)."
  type        = string

  validation {
    condition     = contains(["gateway", "instance"], var.nat_type)
    error_message = "nat_type must be gateway or instance."
  }
}

variable "repository" {
  description = "Repository tag on every resource (01 §10 Tagging)."
  type        = string
  default     = "Saher-Anwar/Sabeel-V2"
}

variable "vpc_cidr" {
  description = "VPC CIDR: 10.40.0.0/20 prod, 10.41.0.0/20 staging (01 §3)."
  type        = string

  validation {
    condition     = contains(["10.40.0.0/20", "10.41.0.0/20"], var.vpc_cidr)
    error_message = "vpc_cidr must be 10.40.0.0/20 (prod) or 10.41.0.0/20 (staging): no overlap with the account's other VPCs (01 §3)."
  }
}

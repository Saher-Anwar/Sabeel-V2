variable "alias_name" {
  description = "Full alias without the `alias/` prefix, e.g. `sabeel-prod-data` (01 A-10)."
  type        = string

  validation {
    condition     = can(regex("^sabeel-(dev|staging|prod|account)-[a-z0-9-]+$", var.alias_name))
    error_message = "alias_name must start with sabeel-<env>- (dev, staging, prod or account) and use lowercase letters, digits and dashes."
  }
}

variable "deletion_window_in_days" {
  description = "Waiting period before a scheduled key deletion completes: 7 for dev stacks (CR-3 §2.1), 30 elsewhere."
  type        = number
  default     = 30

  validation {
    condition     = var.deletion_window_in_days >= 7 && var.deletion_window_in_days <= 30
    error_message = "deletion_window_in_days must be between 7 and 30."
  }
}

variable "description" {
  description = "Human-readable purpose of the key."
  type        = string
}

variable "protect" {
  description = "true selects the key with lifecycle.prevent_destroy (staging, prod); false only for disposable dev stacks (01 §10, CR-3)."
  type        = bool
}

variable "service_grants" {
  description = "Key use by AWS services (CloudTrail, CloudWatch alarms and Budgets publishing to encrypted SNS, ...). Each grant names one service principal, its actions and optional conditions."
  type = list(object({
    sid     = string
    service = string
    actions = list(string)
    conditions = optional(list(object({
      test     = string
      variable = string
      values   = list(string)
    })), [])
  }))
  default = []

  validation {
    condition     = alltrue([for g in var.service_grants : can(regex("^[a-z0-9.-]+\\.amazonaws\\.com$", g.service))])
    error_message = "service must be an AWS service principal such as cloudtrail.amazonaws.com."
  }

  validation {
    condition     = alltrue([for g in var.service_grants : !contains(g.actions, "kms:*")])
    error_message = "No kms:* wildcard grants (01 §8.3)."
  }
}

variable "tags" {
  description = "Tags for the key, e.g. Component and DataClass (01 §10). Provider default_tags add Project, Environment, ManagedBy and Repository."
  type        = map(string)
  default     = {}
}

variable "usage_grants" {
  description = "Key use by IAM principals. via_services limits the grant to calls made through those services (kms:ViaService), e.g. s3.us-east-1.amazonaws.com; conditions add any other condition (e.g. kms:GrantIsForAWSResource)."
  type = list(object({
    sid            = string
    principal_arns = list(string)
    actions        = list(string)
    via_services   = optional(list(string), [])
    conditions = optional(list(object({
      test     = string
      variable = string
      values   = list(string)
    })), [])
  }))
  default = []

  validation {
    condition     = alltrue([for g in var.usage_grants : !contains(g.actions, "kms:*") && length(g.principal_arns) > 0])
    error_message = "Each usage grant needs at least one principal and no kms:* wildcard (01 §8.3)."
  }

  validation {
    condition = alltrue([
      for g in var.usage_grants : !contains(g.actions, "kms:CreateGrant") || (
        length(g.via_services) > 0 &&
        anytrue([for c in g.conditions : c.variable == "kms:GrantIsForAWSResource" && c.test == "Bool" && c.values == tolist(["true"])])
      )
    ])
    error_message = "kms:CreateGrant only through a service (via_services) and with kms:GrantIsForAWSResource = true (01 §8.3, M1-12)."
  }
}

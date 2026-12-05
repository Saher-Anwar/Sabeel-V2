variable "alarm_emails" {
  description = "Addresses subscribed to ops-critical only (04 O-9, 08 P2-12). Supplied as TF_VAR_alarm_emails from a GitHub secret, never committed. Empty in dev (CR-3 §2.1)."
  type        = list(string)
  default     = []
  sensitive   = true
}

variable "budget" {
  description = "Monthly cost budget for this environment, filtered by the Environment cost-allocation tag (01 §7, NFR-25). null creates none (dev stacks: the dev account has one budget, set in its bootstrap)."
  type = object({
    limit_usd       = number
    environment_tag = string
  })
  default = null

  validation {
    condition     = var.budget == null || try(var.budget.limit_usd > 0 && contains(["dev", "staging", "prod"], var.budget.environment_tag), false)
    error_message = "budget.limit_usd must be positive and budget.environment_tag one of dev, staging, prod."
  }
}

variable "kms_key_arn" {
  description = "The environment's data CMK; its key policy must let cloudwatch.amazonaws.com and budgets.amazonaws.com use it (04 O-5)."
  type        = string
}

variable "name_prefix" {
  description = "Resource name prefix, e.g. sabeel-prod- or sabeel-dev-alice- (00 Canonical names)."
  type        = string

  validation {
    condition     = can(regex("^sabeel-(dev|staging|prod|tftest)-([a-z]{2,12}-)?$", var.name_prefix))
    error_message = "name_prefix must be sabeel-<env>- or sabeel-dev-<name>-."
  }
}

variable "tags" {
  description = "Tags for the topics and the budget."
  type        = map(string)
  default     = {}
}

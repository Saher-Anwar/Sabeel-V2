variable "break_glass_role_arns" {
  description = "Roles that may read every secret in addition to its readers (ADR-14). Empty until the Security doc defines the break-glass role (M12)."
  type        = list(string)
  default     = []
}

variable "name_prefix" {
  description = "Path prefix of every secret, ending in a slash: sabeel/<env>/ (ADR-14), sabeel/dev/<name>/ for a dev stack."
  type        = string

  validation {
    condition     = can(regex("^sabeel/(dev|staging|prod|tftest|ci)/([a-z]{2,12}/)?$", var.name_prefix))
    error_message = "name_prefix must be sabeel/<env>/ or sabeel/dev/<name>/ and end with a slash."
  }
}

variable "recovery_window_in_days" {
  description = "Days a deleted secret can be restored: 0 deletes at once (dev stacks only), otherwise 7-30."
  type        = number
  default     = 30

  validation {
    condition     = var.recovery_window_in_days == 0 || (var.recovery_window_in_days >= 7 && var.recovery_window_in_days <= 30)
    error_message = "recovery_window_in_days must be 0 or between 7 and 30."
  }
}

variable "secrets" {
  description = "Secrets to create empty, keyed by the name after the prefix (e.g. stripe/org-key-api). readers are the role ARNs allowed GetSecretValue; every other principal is denied (ADR-14)."
  type = map(object({
    description = string
    readers     = optional(list(string), [])
  }))

  validation {
    condition     = alltrue([for k in keys(var.secrets) : can(regex("^[a-z0-9-]+(/[a-z0-9-]+)*$", k))])
    error_message = "Secret keys must be lowercase path segments, e.g. stripe/org-key-api."
  }
}

variable "tags" {
  description = "Tags for every secret (01 §10: DataClass = secret)."
  type        = map(string)
  default     = {}
}

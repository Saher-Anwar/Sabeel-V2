variable "email" {
  description = "SES sending for Cognito's emails (the email module, staging and prod). null uses Cognito's default sender, limited to 50 emails a day (dev stacks)."
  type = object({
    source_arn   = string
    from_address = string
  })
  default = null
}

variable "name_prefix" {
  description = "Resource name prefix: sabeel-<env>- or sabeel-dev-<name>- (CR-3)."
  type        = string

  validation {
    condition     = can(regex("^sabeel-(dev-[a-z]+|staging|prod)-$", var.name_prefix))
    error_message = "name_prefix must be sabeel-staging-, sabeel-prod- or sabeel-dev-<name>-."
  }
}

variable "protect" {
  description = "Deletion protection on the user pool: true in staging and prod, false in disposable dev stacks (CR-3)."
  type        = bool
}

variable "tags" {
  description = "Tags for every resource, e.g. Component and DataClass (01 §10)."
  type        = map(string)
  default     = {}
}

variable "triggers" {
  description = "The auth-triggers function's live alias: PreSignUp, Pre Token Generation V2_0 and, at cutover, UserMigration (01 §7, 06 §3)."
  type = object({
    function_name = string
    alias_name    = string
    alias_arn     = string
  })
}

variable "user_migration" {
  description = "Attach the UserMigration trigger (cutover only, ADR-12). Never in dev stacks: the dev account has no legacy pool (CR-3 §2.1)."
  type        = bool
  default     = false
}

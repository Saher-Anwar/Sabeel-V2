variable "access_log_retention_days" {
  description = "Retention of the access log group: 90 days in staging and prod (01 A-17), 3 in dev stacks (CR-3 §2.1)."
  type        = number

  validation {
    condition     = contains([1, 3, 5, 7, 14, 30, 60, 90], var.access_log_retention_days)
    error_message = "access_log_retention_days must be a CloudWatch retention value of at most 90 days (01 A-17)."
  }
}

variable "cors_allow_origins" {
  description = "Portal origins allowed by CORS, configured in the gateway so preflights skip the authorizer (01 §7). Empty: no CORS (dev stacks have no portal)."
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for o in var.cors_allow_origins : can(regex("^https://[a-z0-9.-]+(:[0-9]+)?$", o)) || can(regex("^http://localhost:[0-9]+$", o))])
    error_message = "cors_allow_origins must be https origins (or http://localhost:<port>), never *."
  }
}

variable "function" {
  description = "The api function's live alias: the integration target and the target of the invoke permission."
  type = object({
    function_name    = string
    alias_name       = string
    alias_invoke_arn = string
  })
}

variable "jwt_audience" {
  description = "App client IDs whose access tokens are accepted (the client_id claim)."
  type        = list(string)

  validation {
    condition     = length(var.jwt_audience) > 0
    error_message = "jwt_audience needs at least one app client ID."
  }
}

variable "jwt_issuer" {
  description = "Issuer of the access tokens: https://cognito-idp.us-east-1.amazonaws.com/<pool id> (ADR-08)."
  type        = string

  validation {
    condition     = can(regex("^https://cognito-idp\\.us-east-1\\.amazonaws\\.com/us-east-1_[A-Za-z0-9]+$", var.jwt_issuer))
    error_message = "jwt_issuer must be a Cognito user pool issuer URL in us-east-1."
  }
}

variable "name_prefix" {
  description = "Resource name prefix: sabeel-<env>- or sabeel-dev-<name>- (CR-3)."
  type        = string

  validation {
    condition     = can(regex("^sabeel-(dev-[a-z]+|staging|prod)-$", var.name_prefix))
    error_message = "name_prefix must be sabeel-staging-, sabeel-prod- or sabeel-dev-<name>-."
  }
}

variable "stage_throttle" {
  description = "Stage default throttle, 50 rps / burst 100 (02 C-14)."
  type = object({
    rate  = number
    burst = number
  })
  default = { rate = 50, burst = 100 }

  validation {
    condition     = var.stage_throttle.rate > 0 && var.stage_throttle.burst >= var.stage_throttle.rate
    error_message = "stage_throttle needs a positive rate and a burst of at least the rate."
  }
}

variable "tags" {
  description = "Tags for every resource, e.g. Component and DataClass (01 §10)."
  type        = map(string)
  default     = {}
}

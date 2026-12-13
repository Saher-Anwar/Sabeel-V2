variable "alias_managed_by" {
  description = "Who moves the live alias: terraform (dev stacks: the alias follows each published version) or ci (staging, prod: CI moves it after migrate; Terraform ignores the version, 01 §10)."
  type        = string

  validation {
    condition     = contains(["terraform", "ci"], var.alias_managed_by)
    error_message = "alias_managed_by must be terraform or ci."
  }
}

variable "description" {
  description = "Function description."
  type        = string
}

variable "environment_variables" {
  description = "Environment variables: names, ARNs and switches only, never a secret value (ADR-14, 01 §10)."
  type        = map(string)
  default     = {}

  validation {
    condition     = alltrue([for v in values(var.environment_variables) : !can(regex("(^|[^A-Za-z0-9])((sk|rk)_[A-Za-z0-9_]{8,}|whsec_[A-Za-z0-9]{8,})", v))])
    error_message = "environment_variables must not hold a value shaped like a Stripe key or signing secret (ADR-14)."
  }
}

variable "handler" {
  description = "Python handler in the one zip, e.g. app.entrypoints.api.handler (06 B-1)."
  type        = string

  validation {
    condition     = can(regex("^app\\.entrypoints\\.[a-z_]+\\.handler$", var.handler))
    error_message = "handler must be app.entrypoints.<module>.handler."
  }
}

variable "log_retention_days" {
  description = "Retention of the function's log group: 30 days prod, 14 staging, 3 dev stacks (01 A-17, CR-3 §2.1)."
  type        = number

  validation {
    condition     = contains([1, 3, 5, 7, 14, 30], var.log_retention_days)
    error_message = "log_retention_days must be a CloudWatch retention value of at most 30 days (01 A-17)."
  }
}

variable "memory_size" {
  description = "Memory in MB (01 §7: api 1024, worker and jobs and migrate 512, auth-triggers 256)."
  type        = number

  validation {
    condition     = var.memory_size >= 128 && var.memory_size <= 3008
    error_message = "memory_size must be 128-3008 MB."
  }
}

variable "name" {
  description = "Short function name after the prefix: api, worker, jobs, migrate or auth-triggers (01 §7)."
  type        = string

  validation {
    condition     = contains(["api", "worker", "jobs", "migrate", "auth-triggers"], var.name)
    error_message = "name must be api, worker, jobs, migrate or auth-triggers."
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

variable "package" {
  description = "The one zip in the artifacts bucket (06 B-1), and its base64 SHA-256 so a new zip publishes a new version."
  type = object({
    s3_bucket        = string
    s3_key           = string
    source_code_hash = string
  })
}

variable "policy_statements" {
  description = "Extra allow statements of the function's role, resource-scoped (01 §8.1), e.g. rds-db:connect as its database user."
  type = list(object({
    sid       = string
    actions   = list(string)
    resources = list(string)
  }))
  default = []

  validation {
    condition     = alltrue([for s in var.policy_statements : !contains(s.resources, "*") && alltrue([for a in s.actions : !endswith(a, "*")])])
    error_message = "policy_statements must name resources and actions: no * resource and no wildcard action (01 §8.1)."
  }
}

variable "reserved_concurrency" {
  description = "Reserved concurrency (01 A-9: api 40, worker 12, jobs 3, migrate 1); null reserves none (dev stacks, CR-3 §2.4)."
  type        = number
  default     = null

  validation {
    condition     = var.reserved_concurrency == null || try(var.reserved_concurrency >= 1, false)
    error_message = "reserved_concurrency must be null or at least 1."
  }
}

variable "snap_start" {
  description = "SnapStart on published versions: api in prod only (ADR-01, CR-3 §2.1)."
  type        = bool
  default     = false
}

variable "tags" {
  description = "Tags for every resource, e.g. Component and DataClass (01 §10)."
  type        = map(string)
  default     = {}
}

variable "timeout" {
  description = "Timeout in seconds (01 §7: api 20, worker 60, jobs 300, migrate 900, auth-triggers 5)."
  type        = number

  validation {
    condition     = var.timeout >= 1 && var.timeout <= 900
    error_message = "timeout must be 1-900 seconds."
  }
}

variable "tracing" {
  description = "X-Ray active tracing: api, worker and jobs (01 A-17)."
  type        = bool
  default     = false
}

variable "vpc" {
  description = "VPC placement for functions that reach RDS (01 §3): the account VPC, the environment's private subnets and sg-db. null keeps the function outside the VPC (auth-triggers)."
  type = object({
    vpc_id               = string
    subnet_ids           = list(string)
    db_security_group_id = string
  })
  default = null

  validation {
    condition     = var.vpc == null || try(length(var.vpc.subnet_ids) >= 2, false)
    error_message = "vpc.subnet_ids needs the private subnets of both AZs."
  }
}

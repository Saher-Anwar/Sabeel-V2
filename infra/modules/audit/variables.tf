variable "data_event_bucket_arns" {
  description = "Buckets whose object-level events are recorded (S3 data events on the private buckets, 01 A-12). Empty until those buckets exist."
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for a in var.data_event_bucket_arns : can(regex("^arn:aws:s3:::sabeel-[a-z0-9-]+$", a))])
    error_message = "data_event_bucket_arns must be ARNs of sabeel- buckets, without a key suffix."
  }
}

variable "kms_key_arn" {
  description = "The environment's data CMK for the trail and the audit bucket (01 A-10); its policy must let cloudtrail.amazonaws.com generate data keys for this trail."
  type        = string
}

variable "log_retention_days" {
  description = "Retention of the CloudWatch Logs copy of the trail: 30 days (01 A-17, 04 §2.5); 3 in dev stacks (CR-3)."
  type        = number
  default     = 30

  validation {
    condition     = contains([1, 3, 5, 7, 14, 30], var.log_retention_days)
    error_message = "log_retention_days must be a CloudWatch retention value of at most 30 days."
  }
}

variable "name_prefix" {
  description = "Resource name prefix, e.g. sabeel-prod- or sabeel-dev-alice- (00 Canonical names)."
  type        = string

  validation {
    condition     = can(regex("^sabeel-(dev|staging|prod|tftest|account)-([a-z]{2,12}-)?$", var.name_prefix))
    error_message = "name_prefix must be sabeel-<env>-, sabeel-dev-<name>- or sabeel-account-."
  }
}

variable "permissions_boundary_arn" {
  description = "Permissions boundary for the CloudTrail-to-CloudWatch role (01 §8.1)."
  type        = string
  default     = null
}

variable "protect" {
  description = "true protects the audit bucket with prevent_destroy (staging, prod); false only in dev (01 §10, CR-3)."
  type        = bool
}

variable "s3_retention_days" {
  description = "Days the trail's S3 objects are kept: 400 (01 §7, 04 §2.5)."
  type        = number
  default     = 400

  validation {
    condition     = var.s3_retention_days >= 1
    error_message = "s3_retention_days must be at least 1."
  }
}

variable "tags" {
  description = "Tags for every resource (Component = audit)."
  type        = map(string)
  default     = {}
}

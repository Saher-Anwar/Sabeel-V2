variable "bucket_name" {
  description = "Globally unique bucket name, starting with sabeel- (e.g. sabeel-prod-audit-<account id>)."
  type        = string

  validation {
    condition     = can(regex("^sabeel-[a-z0-9-]{3,56}$", var.bucket_name))
    error_message = "bucket_name must start with sabeel- and be 10-63 lowercase letters, digits or dashes."
  }
}

variable "kms_key_arn" {
  description = "Customer-managed key for SSE-KMS (01 A-10: private and audit buckets). null uses the AWS-managed aws/s3 key, or SSE-S3 when sse_algorithm is AES256."
  type        = string
  default     = null
}

variable "lifecycle_rules" {
  description = "Lifecycle rules, added to a fixed rule that aborts incomplete multipart uploads after 7 days. Days set to null are not applied."
  type = list(object({
    id                         = string
    prefix                     = optional(string, "")
    expiration_days            = optional(number)
    noncurrent_expiration_days = optional(number)
  }))
  default = [{ id = "noncurrent-versions", noncurrent_expiration_days = 90 }]

  validation {
    condition     = length(var.lifecycle_rules) > 0
    error_message = "At least one lifecycle rule is required (cost bound, 01 §7)."
  }
}

variable "policy_documents" {
  description = "Extra bucket-policy JSON documents merged with the TLS-only deny (e.g. the CloudTrail write statements)."
  type        = list(string)
  default     = []
}

variable "protect" {
  description = "true selects the bucket with lifecycle.prevent_destroy (state, audit and private buckets outside dev). false lets a dev stack destroy the bucket and its objects (01 §10, CR-3)."
  type        = bool
}

variable "sse_algorithm" {
  description = "aws:kms (default) or AES256 (SSE-S3, only for buckets read anonymously, such as public-media, 01 A-15)."
  type        = string
  default     = "aws:kms"

  validation {
    condition     = contains(["aws:kms", "AES256"], var.sse_algorithm)
    error_message = "sse_algorithm must be aws:kms or AES256."
  }
}

variable "tags" {
  description = "Tags for the bucket, e.g. Component and DataClass (01 §10)."
  type        = map(string)
  default     = {}
}

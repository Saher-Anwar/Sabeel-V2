variable "backup_retention_days" {
  description = "Automated backups and point-in-time recovery window: 14 days in staging and prod (ADR-05), 1 in dev stacks (CR-3 §2.1)."
  type        = number

  validation {
    condition     = var.backup_retention_days >= 1 && var.backup_retention_days <= 35
    error_message = "backup_retention_days must be 1-35: backups are never off."
  }
}

variable "client_security_group_ids" {
  description = "Security groups allowed to reach TCP 5432, by function name: sg-api, sg-worker, sg-jobs, sg-migrate (01 §3). Empty until the functions exist (M3)."
  type        = map(string)
  default     = {}

  validation {
    condition     = alltrue([for id in values(var.client_security_group_ids) : can(regex("^sg-[0-9a-f]+$", id))])
    error_message = "client_security_group_ids values must be security group IDs (sg-...)."
  }
}

variable "instance_class" {
  description = "DB instance class: db.t4g.small in prod, db.t4g.micro in staging and dev stacks (ADR-05, CR-3)."
  type        = string

  validation {
    condition     = contains(["db.t4g.micro", "db.t4g.small", "db.t4g.medium"], var.instance_class)
    error_message = "instance_class must be a Graviton burstable class: db.t4g.micro, db.t4g.small or db.t4g.medium (ADR-05)."
  }
}

variable "kms_key_arn" {
  description = "ARN of the environment's data CMK (01 A-10): storage and Performance Insights."
  type        = string

  validation {
    condition     = can(regex("^arn:aws:kms:us-east-1:[0-9]{12}:key/", var.kms_key_arn))
    error_message = "kms_key_arn must be a KMS key ARN in us-east-1."
  }
}

variable "log_retention_days" {
  description = "Retention of the instance's postgresql and upgrade log groups, at most 30 days (01 A-17)."
  type        = number
  default     = 30

  validation {
    condition     = contains([1, 3, 5, 7, 14, 30], var.log_retention_days)
    error_message = "log_retention_days must be a CloudWatch retention value of at most 30 days (1, 3, 5, 7, 14 or 30)."
  }
}

variable "multi_az" {
  description = "Standby in the second AZ: true in prod only (ADR-05)."
  type        = bool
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
  description = "true: prevent_destroy, deletion protection and a final snapshot (staging, prod); false only for disposable dev stacks (01 §10, CR-3)."
  type        = bool
}

variable "subnet_ids" {
  description = "The environment's isolated subnets, one per AZ (01 §3, CR-5): no route out of the VPC."
  type        = list(string)

  validation {
    condition     = length(var.subnet_ids) >= 2
    error_message = "subnet_ids needs the isolated subnets of both AZs: a DB subnet group spans two AZs."
  }
}

variable "tags" {
  description = "Tags for every resource, e.g. Component and DataClass (01 §10). Provider default_tags add Project, Environment, ManagedBy and Repository."
  type        = map(string)
  default     = {}
}

variable "vpc_id" {
  description = "ID of the account VPC (CR-5), for sg-db."
  type        = string
}

variable "availability_zones" {
  description = "Exactly two AZs in us-east-1, in order a, b (01 A-8)."
  type        = list(string)
  default     = ["us-east-1a", "us-east-1b"]

  validation {
    condition     = length(var.availability_zones) == 2 && alltrue([for az in var.availability_zones : can(regex("^us-east-1[a-f]$", az))])
    error_message = "availability_zones must be two us-east-1 zones (NFR-22)."
  }
}

variable "flow_log_retention_days" {
  description = "Retention of the REJECT flow logs: 30 days in staging and prod (01 A-17), 3 in dev stacks (CR-3 §2.1)."
  type        = number
  default     = 30

  validation {
    condition     = contains([1, 3, 5, 7, 14, 30], var.flow_log_retention_days)
    error_message = "flow_log_retention_days must be a CloudWatch retention value of at most 30 days (1, 3, 5, 7, 14 or 30)."
  }
}

variable "name_prefix" {
  description = "Resource name prefix, e.g. sabeel-prod- or sabeel-dev-alice- (00 Canonical names)."
  type        = string

  validation {
    condition     = can(regex("^sabeel-(dev|staging|prod|tftest)-([a-z]{2,12}-)?$", var.name_prefix))
    error_message = "name_prefix must be sabeel-<env>- or sabeel-dev-<name>-."
  }
}

variable "nat_az" {
  description = "AZ of the single NAT: a or b. Switching to b is the NAT-AZ runbook (01 §9, 08 P2-13); the Elastic IP keeps its address."
  type        = string
  default     = "a"

  validation {
    condition     = contains(["a", "b"], var.nat_az)
    error_message = "nat_az must be a or b."
  }
}

variable "nat_instance_type" {
  description = "Instance type when nat_type = instance (arm64, matches the AL2023 arm64 AMI)."
  type        = string
  default     = "t4g.nano"

  validation {
    condition     = can(regex("^t4g\\.", var.nat_instance_type))
    error_message = "nat_instance_type must be a t4g (arm64) type."
  }
}

variable "nat_type" {
  description = "gateway (prod) or instance (staging and dev: t4g.nano NAT instance), 01 A-8."
  type        = string

  validation {
    condition     = contains(["gateway", "instance"], var.nat_type)
    error_message = "nat_type must be gateway or instance."
  }
}

variable "permissions_boundary_arn" {
  description = "Permissions boundary for the roles this module creates (the flow-log role); every role made by a CI apply role must carry it (01 §8.1)."
  type        = string
  default     = null
}

variable "tags" {
  description = "Tags for every resource (Component = network)."
  type        = map(string)
  default     = {}
}

variable "vpc_cidr" {
  description = "VPC CIDR, a /20: 10.40.0.0/20 prod, 10.41.0.0/20 staging, 10.42.0.0/20 dev (01 §3, CR-3)."
  type        = string

  validation {
    condition     = can(cidrhost(var.vpc_cidr, 0)) && endswith(var.vpc_cidr, "/20")
    error_message = "vpc_cidr must be a valid /20."
  }
}

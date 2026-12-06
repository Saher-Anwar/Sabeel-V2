variable "availability_zones" {
  description = "Exactly two AZs in us-east-1, in order a, b (01 A-8)."
  type        = list(string)
  default     = ["us-east-1a", "us-east-1b"]

  validation {
    condition     = length(var.availability_zones) == 2 && alltrue([for az in var.availability_zones : can(regex("^us-east-1[a-f]$", az))])
    error_message = "availability_zones must be two us-east-1 zones (NFR-22)."
  }
}

variable "environments" {
  description = "Environments with their own private and isolated subnets in this account's VPC (CR-5): dev, staging, prod."
  type        = list(string)

  validation {
    condition     = length(var.environments) > 0 && alltrue([for e in var.environments : contains(["dev", "staging", "prod"], e)])
    error_message = "environments must be a non-empty list of dev, staging and prod."
  }
}

variable "flow_log_retention_days" {
  description = "Retention of the REJECT flow logs, at most 30 days (01 A-17)."
  type        = number
  default     = 30

  validation {
    condition     = contains([1, 3, 5, 7, 14, 30], var.flow_log_retention_days)
    error_message = "flow_log_retention_days must be a CloudWatch retention value of at most 30 days (1, 3, 5, 7, 14 or 30)."
  }
}

variable "name_prefix" {
  description = "Resource name prefix of the account-level network: sabeel-account- (CR-5)."
  type        = string

  validation {
    condition     = var.name_prefix == "sabeel-account-"
    error_message = "name_prefix must be sabeel-account-: the network belongs to the account, not to one environment (CR-5)."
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
  description = "gateway (the legacy account, where prod runs) or instance (the dev account: t4g.nano NAT instance), 01 A-8, CR-5."
  type        = string

  validation {
    condition     = contains(["gateway", "instance"], var.nat_type)
    error_message = "nat_type must be gateway or instance."
  }
}

variable "tags" {
  description = "Tags for every resource (Component = network)."
  type        = map(string)
  default     = {}
}

variable "vpc_cidr" {
  description = "VPC CIDR, a /16: 10.40.0.0/16 in both accounts (CR-5). Each environment gets a fixed /20 of it."
  type        = string

  validation {
    condition     = can(cidrhost(var.vpc_cidr, 0)) && endswith(var.vpc_cidr, "/16")
    error_message = "vpc_cidr must be a valid /16."
  }
}

variable "environment" {
  description = "Deployment environment. This root deploys dev stacks only (CR-3 §2.1)."
  type        = string
  default     = "dev"

  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging or prod."
  }

  validation {
    condition     = var.environment == "dev"
    error_message = "infra/envs/dev deploys environment = dev only; staging and prod have their own roots."
  }
}

variable "expires_at" {
  description = "UTC time after which the hourly preview job destroys this stack (tag ExpiresAt, 8 hours after creation by default, CR-3 §2.1), e.g. 2026-12-05T20:00:00Z."
  type        = string

  validation {
    condition     = can(regex("^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}Z$", var.expires_at)) && can(timeadd(var.expires_at, "0s"))
    error_message = "expires_at must be an RFC 3339 UTC time such as 2026-12-05T20:00:00Z."
  }
}

variable "lambda_zip" {
  description = "Path of the arm64 Lambda zip from scripts/build_zip.sh (06 B-1), relative to this folder: ../../../dist/sabeel-lambda.zip."
  type        = string

  validation {
    condition     = !strcontains(var.lambda_zip, "UNOFFICIAL")
    error_message = "lambda_zip must be the arm64 build: an UNOFFICIAL zip is for local checks only (scripts/build_zip.sh)."
  }
}

variable "name" {
  description = "The developer's handle: names are sabeel-dev-<name>-, state is envs/dev/<name>/ (CR-3 §2.1)."
  type        = string

  validation {
    condition     = can(regex("^[a-z]{2,12}$", var.name))
    error_message = "name must be 2-12 lowercase letters."
  }

  validation {
    condition     = var.name != "tftest"
    error_message = "tftest is reserved: the nightly apply tests use sabeel-dev-tftest- (CR-5, T-TF-05)."
  }
}

variable "repository" {
  description = "Repository tag on every resource (01 §10 Tagging)."
  type        = string
  default     = "Saher-Anwar/Sabeel-V2"
}


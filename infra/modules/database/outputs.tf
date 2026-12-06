output "address" {
  description = "Host name of the instance, for SABEEL_DB_HOST."
  value       = local.instance.address
}

output "arn" {
  description = "ARN of the DB instance."
  value       = local.instance.arn
}

output "identifier" {
  description = "DB instance identifier."
  value       = local.instance.identifier
}

output "master_user_secret_arn" {
  description = "ARN of the RDS-managed master secret (break-glass only, 01 A-6)."
  value       = one(local.instance.master_user_secret[*].secret_arn)
}

output "port" {
  description = "PostgreSQL port."
  value       = local.instance.port
}

output "resource_id" {
  description = "DbiResourceId, for the rds-db:connect ARNs of the function roles (01 §8.1)."
  value       = local.instance.resource_id
}

output "security_group_id" {
  description = "ID of sg-db, the target of the functions' 5432 egress rules (01 §3)."
  value       = aws_security_group.db.id
}

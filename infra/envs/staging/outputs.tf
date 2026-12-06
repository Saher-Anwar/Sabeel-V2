output "budget_name" {
  description = "Name of the environment budget."
  value       = module.observability.budget_name
}

output "data_key_arn" {
  description = "ARN of the environment's data CMK."
  value       = module.data_key.key_arn
}

output "isolated_subnet_ids" {
  description = "This environment's isolated subnets in the account VPC (RDS, CR-5)."
  value       = sort(data.aws_subnets.isolated.ids)
}

output "private_subnet_ids" {
  description = "This environment's private subnets in the account VPC (Lambda ENIs, CR-5)."
  value       = sort(data.aws_subnets.private.ids)
}

output "name_prefix" {
  description = "Name prefix of every resource in this environment."
  value       = local.name_prefix
}

output "secret_names" {
  description = "Names of the empty secrets; values are set out-of-band (ADR-14)."
  value       = module.secrets.names
}

output "topic_arns" {
  description = "ops-critical and ops-warning topic ARNs."
  value       = module.observability.topic_arns
}

output "trail_arn" {
  description = "ARN of the account trail, or null when another root owns it."
  value       = try(module.audit[0].trail_arn, null)
}

output "vpc_id" {
  description = "ID of the account's VPC (CR-5)."
  value       = data.aws_vpc.account.id
}

output "database" {
  description = "The RDS instance: identifier, endpoint, DbiResourceId (rds-db:connect ARNs), sg-db and the break-glass master secret."
  value = {
    identifier             = module.database.identifier
    address                = module.database.address
    port                   = module.database.port
    resource_id            = module.database.resource_id
    security_group_id      = module.database.security_group_id
    master_user_secret_arn = module.database.master_user_secret_arn
  }
}

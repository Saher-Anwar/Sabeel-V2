output "data_key_arn" {
  description = "ARN of the stack's data CMK."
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
  description = "Name prefix of every resource in this stack."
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

output "api_endpoint" {
  description = "The HTTP API's execute-api URL (no custom domain in dev, CR-3 §2.1), e.g. <url>/v1/health."
  value       = module.http_api.endpoint
}

output "functions" {
  description = "Function names, for invoking migrate and reading logs."
  value = {
    api           = module.api.function_name
    migrate       = module.migrate.function_name
    auth_triggers = module.auth_triggers.function_name
  }
}

output "identity" {
  description = "The stack's user pool and the portal app client."
  value = {
    user_pool_id = module.identity.user_pool_id
    client_id    = module.identity.client_id
  }
}

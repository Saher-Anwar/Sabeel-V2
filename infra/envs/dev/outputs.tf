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

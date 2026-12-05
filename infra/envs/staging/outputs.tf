output "budget_name" {
  description = "Name of the environment budget."
  value       = module.observability.budget_name
}

output "data_key_arn" {
  description = "ARN of the environment's data CMK."
  value       = module.data_key.key_arn
}

output "name_prefix" {
  description = "Name prefix of every resource in this environment."
  value       = local.name_prefix
}

output "nat_public_ip" {
  description = "Egress address of the environment (the NAT's Elastic IP; Stripe key access policies, 00 OQ-6)."
  value       = module.network.nat_public_ip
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
  description = "ID of the environment's VPC."
  value       = module.network.vpc_id
}

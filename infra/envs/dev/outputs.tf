output "data_key_arn" {
  description = "ARN of the stack's data CMK."
  value       = module.data_key.key_arn
}

output "name_prefix" {
  description = "Name prefix of every resource in this stack."
  value       = local.name_prefix
}

output "nat_public_ip" {
  description = "Egress address of the stack (its NAT's Elastic IP)."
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
  description = "ARN of the stack's CloudTrail trail."
  value       = module.audit.trail_arn
}

output "vpc_id" {
  description = "ID of the stack's VPC."
  value       = module.network.vpc_id
}

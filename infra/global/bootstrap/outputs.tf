output "boundary_policies" {
  description = "Boundary policy ARN and JSON per environment (T-TF-07 simulates these)."
  value       = { for e, p in aws_iam_policy.boundary : e => { arn = p.arn, json = p.policy } }
}

output "deploy_role_arns" {
  description = "Deploy role ARN per environment, for the GitHub variables of the workflows."
  value       = { for e, r in aws_iam_role.deploy : e => r.arn }
}

output "guard_policy_json" {
  description = "The CI data-read deny policy (T-TF-07 simulates it with the boundary)."
  value       = data.aws_iam_policy_document.guard.json
}

output "nat_public_ip" {
  description = "The account's egress address (the NAT's Elastic IP; Stripe key access policies, 00 OQ-6)."
  value       = module.network.nat_public_ip
}

output "network" {
  description = "Per environment: its /20, private and isolated subnet IDs (CR-5)."
  value       = module.network.environments
}

output "oidc_provider_arn" {
  description = "ARN of the GitHub OIDC provider."
  value       = aws_iam_openid_connect_provider.github.arn
}

output "plan_role_arn" {
  description = "ARN of sabeel-ci-plan, for the GitHub variables of the workflows."
  value       = aws_iam_role.plan.arn
}

output "vpc_id" {
  description = "ID of the account's VPC (CR-5)."
  value       = module.network.vpc_id
}

output "state_bucket_name" {
  description = "Terraform state bucket of this account (-backend-config=bucket=...)."
  value       = module.state_bucket.id
}

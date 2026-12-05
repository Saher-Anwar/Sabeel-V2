output "arns" {
  description = "Secret ARNs keyed like var.secrets."
  value       = { for k, s in aws_secretsmanager_secret.main : k => s.arn }
}

output "names" {
  description = "Secret names keyed like var.secrets (Lambda environment variables carry names only, 01 §10)."
  value       = { for k, s in aws_secretsmanager_secret.main : k => s.name }
}

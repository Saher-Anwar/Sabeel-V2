output "alias_name" {
  description = "Alias of the key, including the alias/ prefix."
  value       = aws_kms_alias.main.name
}

output "key_arn" {
  description = "ARN of the key."
  value       = local.key.arn
}

output "key_id" {
  description = "ID of the key."
  value       = local.key.key_id
}

output "policy_json" {
  description = "The key policy, for tests and reviews."
  value       = data.aws_iam_policy_document.key.json
}

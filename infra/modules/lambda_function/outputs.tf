output "alias_arn" {
  description = "ARN of the live alias: what API Gateway, Cognito and CI invoke."
  value       = local.alias.arn
}

output "alias_invoke_arn" {
  description = "Invoke ARN of the live alias, for the API Gateway integration."
  value       = local.alias.invoke_arn
}

output "alias_name" {
  description = "Name of the alias, live."
  value       = local.alias.name
}

output "function_name" {
  description = "Function name."
  value       = aws_lambda_function.main.function_name
}

output "log_group_name" {
  description = "The function's log group."
  value       = aws_cloudwatch_log_group.main.name
}

output "role_arn" {
  description = "ARN of the execution role, e.g. for secret and key policies."
  value       = aws_iam_role.main.arn
}

output "security_group_id" {
  description = "ID of the function's security group (sg-<function>), null outside the VPC."
  value       = one(aws_security_group.main[*].id)
}

output "version" {
  description = "The version this apply published."
  value       = aws_lambda_function.main.version
}

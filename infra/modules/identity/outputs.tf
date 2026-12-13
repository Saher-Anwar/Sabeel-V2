output "client_id" {
  description = "ID of the portal app client: the audience of the JWT authorizer."
  value       = aws_cognito_user_pool_client.portal.id
}

output "issuer" {
  description = "Issuer URL of the pool's tokens, for the JWT authorizer."
  value       = "https://${aws_cognito_user_pool.main.endpoint}"
}

output "user_pool_arn" {
  description = "ARN of the user pool, e.g. for cognito-idp:ListUsers on the auth-triggers role."
  value       = aws_cognito_user_pool.main.arn
}

output "user_pool_id" {
  description = "ID of the user pool."
  value       = aws_cognito_user_pool.main.id
}

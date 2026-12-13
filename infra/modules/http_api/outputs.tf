output "access_log_group_name" {
  description = "The access log group."
  value       = aws_cloudwatch_log_group.access.name
}

output "api_id" {
  description = "ID of the HTTP API."
  value       = aws_apigatewayv2_api.main.id
}

output "endpoint" {
  description = "The execute-api URL of the $default stage, e.g. https://<id>.execute-api.us-east-1.amazonaws.com."
  value       = aws_apigatewayv2_api.main.api_endpoint
}

output "public_route_keys" {
  description = "The route keys that take no token (02 §2)."
  value       = sort(keys(local.public_routes))
}

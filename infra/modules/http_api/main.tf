# The single public entry (01 §7): HTTP API, JWT authorizer on ANY /v1/{proxy+}, the 11 public routes
# of 02 §2 with their own throttles, the $default stage with access logs, integration on api:live.
# The custom domain and its ACM certificate come with staging and prod (dev stacks use the
# execute-api URL, CR-3 §2.1).
resource "aws_apigatewayv2_api" "main" {
  name          = local.name
  description   = "Sabeel API /v1 (02)"
  protocol_type = "HTTP"
  tags          = var.tags

  dynamic "cors_configuration" {
    for_each = length(var.cors_allow_origins) > 0 ? [1] : []

    content {
      allow_origins  = var.cors_allow_origins
      allow_methods  = ["GET", "POST", "PUT", "PATCH", "DELETE"]
      allow_headers  = ["authorization", "content-type", "idempotency-key", "if-match", "x-request-id"]
      expose_headers = ["etag", "location", "retry-after", "x-request-id", "idempotent-replayed"]
      max_age        = 600
    }
  }
}

resource "aws_apigatewayv2_authorizer" "jwt" {
  api_id           = aws_apigatewayv2_api.main.id
  name             = "cognito"
  authorizer_type  = "JWT"
  identity_sources = ["$request.header.Authorization"]

  jwt_configuration {
    issuer   = var.jwt_issuer
    audience = var.jwt_audience
  }
}

resource "aws_apigatewayv2_integration" "api" {
  api_id                 = aws_apigatewayv2_api.main.id
  integration_type       = "AWS_PROXY"
  integration_uri        = var.function.alias_invoke_arn
  payload_format_version = "2.0"
  timeout_milliseconds   = 30000
}

# Deny by default: everything under /v1 needs a valid access token (02 C-16).
resource "aws_apigatewayv2_route" "authorized" {
  api_id             = aws_apigatewayv2_api.main.id
  route_key          = "ANY /v1/{proxy+}"
  target             = "integrations/${aws_apigatewayv2_integration.api.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.jwt.id
}

resource "aws_apigatewayv2_route" "public" {
  #checkov:skip=CKV_AWS_309:The 11 public routes of 02 §2 take no token by design; each has its own throttle (02 C-14).
  for_each = local.public_routes

  api_id             = aws_apigatewayv2_api.main.id
  route_key          = each.key
  target             = "integrations/${aws_apigatewayv2_integration.api.id}"
  authorization_type = "NONE"
}

resource "aws_cloudwatch_log_group" "access" {
  #checkov:skip=CKV_AWS_158:Log groups use the service-owned key, not a CMK (01 A-10).
  #checkov:skip=CKV_AWS_338:Retention is at most 90 days by design to bound PII retention (01 A-17).
  name              = "/aws/apigateway/${local.name}"
  retention_in_days = var.access_log_retention_days
  tags              = var.tags
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.main.id
  name        = "$default"
  auto_deploy = true
  tags        = var.tags

  default_route_settings {
    throttling_rate_limit  = var.stage_throttle.rate
    throttling_burst_limit = var.stage_throttle.burst
  }

  dynamic "route_settings" {
    for_each = local.public_routes

    content {
      route_key              = route_settings.key
      throttling_rate_limit  = route_settings.value.rate
      throttling_burst_limit = route_settings.value.burst
    }
  }

  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.access.arn
    format          = local.access_log_format
  }

  depends_on = [aws_apigatewayv2_route.public]
}

# Only this API may invoke the alias (01 §8.1).
resource "aws_lambda_permission" "api" {
  statement_id  = "AllowHttpApi"
  action        = "lambda:InvokeFunction"
  function_name = var.function.function_name
  qualifier     = var.function.alias_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.main.execution_arn}/*/*"
}

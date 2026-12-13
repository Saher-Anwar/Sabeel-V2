# T-TF-01 (http_api): JWT authorizer on ANY /v1/{proxy+}, the 11 public routes of 02 §2 with the
# throttles of 02 C-14, stage throttle 50/100, access logs without headers or bodies, invoke only
# through this API on the live alias (01 §7, §8.1, §8.3).
mock_provider "aws" {
  mock_resource "aws_apigatewayv2_api" {
    override_during = plan
    defaults = {
      id            = "a1b2c3d4e5"
      execution_arn = "arn:aws:execute-api:us-east-1:111122223333:a1b2c3d4e5"
    }
  }

  mock_resource "aws_apigatewayv2_authorizer" {
    override_during = plan
    defaults = {
      id = "auth01"
    }
  }

  mock_resource "aws_apigatewayv2_integration" {
    override_during = plan
    defaults = {
      id = "intg01"
    }
  }

  mock_resource "aws_cloudwatch_log_group" {
    override_during = plan
    defaults = {
      arn = "arn:aws:logs:us-east-1:111122223333:log-group:/aws/apigateway/sabeel-prod-api"
    }
  }
}

variables {
  name_prefix               = "sabeel-prod-"
  jwt_issuer                = "https://cognito-idp.us-east-1.amazonaws.com/us-east-1_AbCdEf123"
  jwt_audience              = ["client123"]
  access_log_retention_days = 90
  cors_allow_origins        = ["https://portal.example.org"]

  function = {
    function_name    = "sabeel-prod-api"
    alias_name       = "live"
    alias_invoke_arn = "arn:aws:apigateway:us-east-1:lambda:path/2015-03-31/functions/arn:aws:lambda:us-east-1:111122223333:function:sabeel-prod-api:live/invocations"
  }

  tags = { Component = "api", DataClass = "internal" }
}

run "everything_under_v1_needs_a_token_except_the_public_routes" {
  command = plan

  assert {
    condition = alltrue([
      aws_apigatewayv2_route.authorized.route_key == "ANY /v1/{proxy+}",
      aws_apigatewayv2_route.authorized.authorization_type == "JWT",
      aws_apigatewayv2_route.authorized.authorizer_id == "auth01",
    ])
    error_message = "ANY /v1/{proxy+} goes through the JWT authorizer (02 C-16)."
  }

  assert {
    condition = alltrue([
      aws_apigatewayv2_authorizer.jwt.authorizer_type == "JWT",
      aws_apigatewayv2_authorizer.jwt.jwt_configuration[0].issuer == var.jwt_issuer,
      aws_apigatewayv2_authorizer.jwt.jwt_configuration[0].audience == toset(var.jwt_audience),
    ])
    error_message = "The authorizer checks the pool's issuer and the app client (ADR-08)."
  }

  assert {
    condition     = length(aws_apigatewayv2_route.public) == 11 && alltrue([for r in aws_apigatewayv2_route.public : r.authorization_type == "NONE"])
    error_message = "Exactly the 11 public routes of 02 §2 take no token."
  }

  assert {
    condition = alltrue([
      aws_apigatewayv2_integration.api.integration_type == "AWS_PROXY",
      aws_apigatewayv2_integration.api.payload_format_version == "2.0",
      aws_apigatewayv2_integration.api.integration_uri == var.function.alias_invoke_arn,
    ])
    error_message = "Every route invokes the live alias with payload 2.0 (01 §6 #8)."
  }
}

run "throttles_follow_c14" {
  command = plan

  assert {
    condition = alltrue([
      aws_apigatewayv2_stage.default.name == "$default",
      aws_apigatewayv2_stage.default.default_route_settings[0].throttling_rate_limit == 50,
      aws_apigatewayv2_stage.default.default_route_settings[0].throttling_burst_limit == 100,
    ])
    error_message = "The $default stage throttles at 50 rps / burst 100 (02 C-14)."
  }

  assert {
    condition = alltrue([
      for s in aws_apigatewayv2_stage.default.route_settings :
      (s.route_key == "POST /v1/public/checkout-sessions" && s.throttling_rate_limit == 2 && s.throttling_burst_limit == 5) ||
      (s.route_key == "POST /v1/stripe/events" && s.throttling_rate_limit == 25 && s.throttling_burst_limit == 50) ||
      (startswith(s.route_key, "GET ") && s.throttling_rate_limit == 10 && s.throttling_burst_limit == 20)
    ])
    error_message = "Public GETs 10/20, /stripe/events 25/50, guest checkout 2/5 (02 C-14)."
  }

  assert {
    condition     = sort([for s in aws_apigatewayv2_stage.default.route_settings : s.route_key]) == output.public_route_keys && length(output.public_route_keys) == 11
    error_message = "Every public route has its own throttle (02 C-14)."
  }
}

run "access_logs_hold_no_headers_or_bodies" {
  command = plan

  assert {
    condition = alltrue([
      aws_cloudwatch_log_group.access.retention_in_days == 90,
      aws_apigatewayv2_stage.default.access_log_settings[0].destination_arn == "arn:aws:logs:us-east-1:111122223333:log-group:/aws/apigateway/sabeel-prod-api",
    ])
    error_message = "Access logs go to their own log group, kept 90 days (01 A-17)."
  }

  assert {
    condition = alltrue([
      for k in ["requestId", "routeKey", "status", "sub"] :
      contains(keys(jsondecode(aws_apigatewayv2_stage.default.access_log_settings[0].format)), k)
    ])
    error_message = "The access log holds requestId, routeKey, status and sub (01 §8.3)."
  }

  assert {
    condition     = !strcontains(aws_apigatewayv2_stage.default.access_log_settings[0].format, "header") && !strcontains(aws_apigatewayv2_stage.default.access_log_settings[0].format, "body") && !strcontains(aws_apigatewayv2_stage.default.access_log_settings[0].format, "sourceIp")
    error_message = "The access log holds no headers, bodies or client IPs (01 §8.3)."
  }
}

run "only_this_api_invokes_the_alias" {
  command = plan

  assert {
    condition = alltrue([
      aws_lambda_permission.api.principal == "apigateway.amazonaws.com",
      aws_lambda_permission.api.qualifier == "live",
      aws_lambda_permission.api.source_arn == "arn:aws:execute-api:us-east-1:111122223333:a1b2c3d4e5/*/*",
    ])
    error_message = "The invoke permission is on api:live with SourceArn = this API (01 §8.1)."
  }

  assert {
    condition = alltrue([
      aws_apigatewayv2_api.main.cors_configuration[0].allow_origins == toset(var.cors_allow_origins),
      !contains(aws_apigatewayv2_api.main.cors_configuration[0].allow_origins, "*"),
    ])
    error_message = "CORS allows the portal origins only (01 §7)."
  }
}

run "dev_stack_has_no_cors" {
  command = plan

  variables {
    name_prefix               = "sabeel-dev-alice-"
    cors_allow_origins        = []
    access_log_retention_days = 3
  }

  assert {
    condition     = length(aws_apigatewayv2_api.main.cors_configuration) == 0 && aws_apigatewayv2_api.main.name == "sabeel-dev-alice-api"
    error_message = "No portal origin, no CORS block."
  }
}

run "rejects_wildcard_origin" {
  command = plan

  variables {
    cors_allow_origins = ["*"]
  }

  expect_failures = [var.cors_allow_origins]
}

run "rejects_issuer_outside_cognito" {
  command = plan

  variables {
    jwt_issuer = "https://example.org/issuer"
  }

  expect_failures = [var.jwt_issuer]
}

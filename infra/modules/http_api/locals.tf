locals {
  name = "${var.name_prefix}api"

  # The public routes of 02 §2 with their throttles (02 C-14). tests/unit/api checks them against
  # PUBLIC_ROUTES, so the gateway and the app cannot drift.
  public_routes = jsondecode(file("${path.module}/public_routes.json"))

  # Access logs hold no headers and no bodies (01 §8.3).
  access_log_format = jsonencode({
    requestId          = "$context.requestId"
    requestTime        = "$context.requestTimeEpoch"
    routeKey           = "$context.routeKey"
    status             = "$context.status"
    responseLength     = "$context.responseLength"
    responseLatency    = "$context.responseLatency"
    integrationLatency = "$context.integrationLatency"
    integrationError   = "$context.integrationErrorMessage"
    authorizerError    = "$context.authorizer.error"
    sub                = "$context.authorizer.claims.sub"
  })
}

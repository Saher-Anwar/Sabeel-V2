# The environment's Cognito user pool (ADR-08, 01 §7): Essentials, email username, case-insensitive,
# optional TOTP (enforced for staff per the security doc), the auth-triggers, 60-minute access tokens.
resource "aws_cognito_user_pool" "main" {
  name                     = "${var.name_prefix}users"
  user_pool_tier           = "ESSENTIALS"
  username_attributes      = ["email"]
  auto_verified_attributes = ["email"]
  deletion_protection      = var.protect ? "ACTIVE" : "INACTIVE"
  mfa_configuration        = "OPTIONAL"
  tags                     = var.tags

  username_configuration {
    case_sensitive = false
  }

  software_token_mfa_configuration {
    enabled = true
  }

  account_recovery_setting {
    recovery_mechanism {
      name     = "verified_email"
      priority = 1
    }
  }

  admin_create_user_config {
    allow_admin_create_user_only = false # self sign-up (FR-1)
  }

  email_configuration {
    email_sending_account = var.email == null ? "COGNITO_DEFAULT" : "DEVELOPER"
    source_arn            = try(var.email.source_arn, null)
    from_email_address    = try(var.email.from_address, null)
  }

  lambda_config {
    pre_sign_up    = var.triggers.alias_arn
    user_migration = var.user_migration ? var.triggers.alias_arn : null

    # V2_0 can change access tokens: it adds the verified email claim (CR-7 §2.1).
    pre_token_generation_config {
      lambda_arn     = var.triggers.alias_arn
      lambda_version = "V2_0"
    }
  }
}

# The portal: a public client (no secret) that signs in with SRP (01 §5.1).
resource "aws_cognito_user_pool_client" "portal" {
  name         = "portal"
  user_pool_id = aws_cognito_user_pool.main.id

  generate_secret               = false
  explicit_auth_flows           = ["ALLOW_USER_SRP_AUTH", "ALLOW_REFRESH_TOKEN_AUTH"]
  prevent_user_existence_errors = "ENABLED"
  enable_token_revocation       = true

  access_token_validity  = 60
  id_token_validity      = 60
  refresh_token_validity = 30

  token_validity_units {
    access_token  = "minutes"
    id_token      = "minutes"
    refresh_token = "days"
  }
}

# Only this pool invokes the triggers' alias.
resource "aws_lambda_permission" "cognito" {
  statement_id  = "AllowCognitoUserPool"
  action        = "lambda:InvokeFunction"
  function_name = var.triggers.function_name
  qualifier     = var.triggers.alias_name
  principal     = "cognito-idp.amazonaws.com"
  source_arn    = aws_cognito_user_pool.main.arn
}

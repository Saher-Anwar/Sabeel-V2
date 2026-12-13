# T-TF-01 (identity): Essentials pool, email username, case-insensitive, optional TOTP, PreSignUp and
# Pre Token Generation V2_0 on the auth-triggers alias, UserMigration only when asked, public SRP
# client with 60-minute access tokens (ADR-08, 01 §7, CR-7).
mock_provider "aws" {
  mock_resource "aws_cognito_user_pool" {
    override_during = plan
    defaults = {
      id       = "us-east-1_AbCdEf123"
      arn      = "arn:aws:cognito-idp:us-east-1:111122223333:userpool/us-east-1_AbCdEf123"
      endpoint = "cognito-idp.us-east-1.amazonaws.com/us-east-1_AbCdEf123"
    }
  }
}

variables {
  name_prefix = "sabeel-prod-"
  protect     = true

  triggers = {
    function_name = "sabeel-prod-auth-triggers"
    alias_name    = "live"
    alias_arn     = "arn:aws:lambda:us-east-1:111122223333:function:sabeel-prod-auth-triggers:live"
  }

  tags = { Component = "api", DataClass = "pii" }
}

run "pool_settings_follow_adr08" {
  command = plan

  assert {
    condition = alltrue([
      aws_cognito_user_pool.main.name == "sabeel-prod-users",
      aws_cognito_user_pool.main.user_pool_tier == "ESSENTIALS",
      aws_cognito_user_pool.main.username_attributes == toset(["email"]),
      !aws_cognito_user_pool.main.username_configuration[0].case_sensitive,
      aws_cognito_user_pool.main.deletion_protection == "ACTIVE",
    ])
    error_message = "Essentials pool, email username, case-insensitive, protected outside dev (01 §7)."
  }

  assert {
    condition = alltrue([
      aws_cognito_user_pool.main.mfa_configuration == "OPTIONAL",
      aws_cognito_user_pool.main.software_token_mfa_configuration[0].enabled,
    ])
    error_message = "TOTP is available for staff (ADR-08)."
  }

  assert {
    condition = alltrue([
      aws_cognito_user_pool.main.lambda_config[0].pre_sign_up == var.triggers.alias_arn,
      aws_cognito_user_pool.main.lambda_config[0].pre_token_generation_config[0].lambda_arn == var.triggers.alias_arn,
      aws_cognito_user_pool.main.lambda_config[0].pre_token_generation_config[0].lambda_version == "V2_0",
      aws_cognito_user_pool.main.lambda_config[0].user_migration == null,
    ])
    error_message = "PreSignUp and Pre Token Generation V2_0 on the alias; no UserMigration unless asked (CR-7, CR-3)."
  }

  assert {
    condition = alltrue([
      aws_lambda_permission.cognito.principal == "cognito-idp.amazonaws.com",
      aws_lambda_permission.cognito.qualifier == "live",
      aws_lambda_permission.cognito.source_arn == "arn:aws:cognito-idp:us-east-1:111122223333:userpool/us-east-1_AbCdEf123",
    ])
    error_message = "Only this pool invokes the triggers' alias."
  }

  assert {
    condition     = output.issuer == "https://cognito-idp.us-east-1.amazonaws.com/us-east-1_AbCdEf123"
    error_message = "The issuer is the pool's endpoint over https."
  }
}

run "portal_client_is_public_srp_with_short_access_tokens" {
  command = plan

  assert {
    condition = alltrue([
      !aws_cognito_user_pool_client.portal.generate_secret,
      aws_cognito_user_pool_client.portal.explicit_auth_flows == toset(["ALLOW_USER_SRP_AUTH", "ALLOW_REFRESH_TOKEN_AUTH"]),
      aws_cognito_user_pool_client.portal.prevent_user_existence_errors == "ENABLED",
      aws_cognito_user_pool_client.portal.enable_token_revocation,
    ])
    error_message = "A public client that signs in with SRP only (01 §5.1)."
  }

  assert {
    condition = alltrue([
      aws_cognito_user_pool_client.portal.access_token_validity == 60,
      aws_cognito_user_pool_client.portal.token_validity_units[0].access_token == "minutes",
    ])
    error_message = "Access tokens live 60 minutes (01 §7)."
  }
}

run "cutover_attaches_user_migration" {
  command = plan

  variables {
    user_migration = true
  }

  assert {
    condition     = aws_cognito_user_pool.main.lambda_config[0].user_migration == var.triggers.alias_arn
    error_message = "user_migration = true attaches the UserMigration trigger (ADR-12)."
  }
}

run "dev_pool_is_unprotected_with_default_email" {
  command = plan

  variables {
    name_prefix = "sabeel-dev-alice-"
    protect     = false
  }

  assert {
    condition = alltrue([
      aws_cognito_user_pool.main.deletion_protection == "INACTIVE",
      aws_cognito_user_pool.main.email_configuration[0].email_sending_account == "COGNITO_DEFAULT",
    ])
    error_message = "A dev pool can be destroyed and sends with Cognito's default sender (CR-3 §2.1)."
  }
}

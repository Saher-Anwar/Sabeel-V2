# T-TF-01 (secrets): empty secrets, one deny-by-default resource policy each (ADR-14).
mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = {
      json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}"
    }
  }
}

variables {
  name_prefix = "sabeel/prod/"
  secrets = {
    "stripe/org-key-api"    = { description = "api key", readers = ["arn:aws:iam::111122223333:role/sabeel-prod-api"] }
    "stripe/org-key-worker" = { description = "worker key" }
  }
}

run "every_secret_has_a_policy_and_no_value" {
  command = plan

  assert {
    condition     = aws_secretsmanager_secret.main["stripe/org-key-api"].name == "sabeel/prod/stripe/org-key-api"
    error_message = "Names must be <prefix><key> (ADR-14)."
  }

  assert {
    condition     = length(aws_secretsmanager_secret_policy.main) == length(var.secrets)
    error_message = "Every secret needs a resource policy (T-TF-03)."
  }

  assert {
    condition     = alltrue([for p in aws_secretsmanager_secret_policy.main : p.block_public_policy])
    error_message = "Public secret policies must be blocked."
  }

  assert {
    condition     = aws_secretsmanager_secret.main["stripe/org-key-api"].recovery_window_in_days == 30
    error_message = "Shared environments keep the 30-day recovery window."
  }
}

run "readers_are_excepted_from_the_deny" {
  command = plan

  assert {
    condition = alltrue([
      for s in data.aws_iam_policy_document.main["stripe/org-key-api"].statement :
      s.effect == "Deny" && contains(s.actions, "secretsmanager:GetSecretValue") &&
      one(s.condition).variable == "aws:PrincipalArn" &&
      one(s.condition).values == tolist(["arn:aws:iam::111122223333:role/sabeel-prod-api"])
    ])
    error_message = "Only the readers may be excepted from the GetSecretValue deny."
  }
}

run "no_reader_means_unconditional_deny" {
  command = plan

  assert {
    condition = alltrue([
      for s in data.aws_iam_policy_document.main["stripe/org-key-worker"].statement :
      s.effect == "Deny" && length(s.condition) == 0
    ])
    error_message = "A secret without readers must deny GetSecretValue to everyone."
  }
}

run "break_glass_added_to_every_secret" {
  command = plan

  variables {
    break_glass_role_arns = ["arn:aws:iam::111122223333:role/sabeel-prod-break-glass"]
  }

  assert {
    condition = alltrue([
      for k, d in data.aws_iam_policy_document.main :
      contains(one(one(d.statement).condition).values, "arn:aws:iam::111122223333:role/sabeel-prod-break-glass")
    ])
    error_message = "The break-glass role must be excepted on every secret."
  }
}

run "rejects_prefix_without_slash" {
  command = plan

  variables {
    name_prefix = "sabeel/prod"
  }

  expect_failures = [var.name_prefix]
}

run "rejects_bad_recovery_window" {
  command = plan

  variables {
    recovery_window_in_days = 3
  }

  expect_failures = [var.recovery_window_in_days]
}

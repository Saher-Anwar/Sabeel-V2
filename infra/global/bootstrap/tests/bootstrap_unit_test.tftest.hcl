# T-TF-01 / T-TF-02 (bootstrap). The boundary's behaviour is T-TF-07 (scripts/tf_boundary_check.py).
mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = {
      account_id = "111122223333"
    }
  }

  mock_data "aws_iam_policy_document" {
    defaults = {
      json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}"
    }
  }

  mock_data "aws_region" {
    defaults = {
      region = "us-east-1"
    }
  }

  mock_data "aws_ami" {
    defaults = {
      id = "ami-0123456789abcdef0"
    }
  }

  mock_resource "aws_iam_policy" {
    defaults = {
      arn = "arn:aws:iam::111122223333:policy/sabeel-boundary-x"
    }
  }

  mock_resource "aws_cloudtrail" {
    override_during = plan
    defaults = {
      arn = "arn:aws:cloudtrail:us-east-1:111122223333:trail/sabeel-account-trail"
    }
  }

  mock_resource "aws_kms_key" {
    override_during = plan
    defaults = {
      arn = "arn:aws:kms:us-east-1:111122223333:key/11111111-2222-3333-4444-555555555555"
    }
  }

  mock_resource "aws_iam_openid_connect_provider" {
    defaults = {
      arn = "arn:aws:iam::111122223333:oidc-provider/token.actions.githubusercontent.com"
    }
  }
}

run "dev_account_has_ci_dev_and_ci_plan" {
  command = plan

  variables {
    environment        = "dev"
    hosts_staging_prod = false
  }

  assert {
    condition     = keys(aws_iam_role.deploy) == ["dev"] && aws_iam_role.deploy["dev"].name == "sabeel-ci-dev"
    error_message = "Without staging and prod, the dev account gets the ci-dev role only (CR-3 §2.3)."
  }

  assert {
    condition     = aws_iam_role.plan.name == "sabeel-ci-plan"
    error_message = "Every account gets ci-plan."
  }

  assert {
    condition     = length(aws_budgets_budget.dev_account) == 1
    error_message = "The dev account has one account budget (CR-3 §2.1)."
  }

  assert {
    condition     = length(module.account_trail) == 1 && module.account_trail[0].trail_arn == "arn:aws:cloudtrail:us-east-1:111122223333:trail/sabeel-account-trail"
    error_message = "The dev account has one trail, in its bootstrap (01 A-12)."
  }

  assert {
    condition = alltrue([
      for s in data.aws_iam_policy_document.deploy_trust["dev"].statement : anytrue([
        for c in s.condition : c.variable == "token.actions.githubusercontent.com:sub" &&
        c.values == tolist(["repo:Saher-Anwar@77479135/Sabeel-V2@1484747686:environment:dev"])
      ])
    ])
    error_message = "ci-dev trusts only the dev GitHub environment of this repo."
  }
}

run "dev_account_hosts_staging_and_prod_for_now" {
  command = plan

  variables {
    environment = "dev"
  }

  assert {
    condition     = keys(aws_iam_role.deploy) == ["dev", "prod", "staging"]
    error_message = "By default the dev account also has the staging and prod roles (CR-4)."
  }

  assert {
    condition     = aws_iam_role.deploy["prod"].name == "sabeel-ci-apply-prod" && aws_iam_role.deploy["staging"].name == "sabeel-ci-apply-staging"
    error_message = "Staging and prod keep their role names in the dev account (CR-4)."
  }

  assert {
    condition     = toset(keys(aws_iam_policy.boundary)) == toset(["dev", "staging", "prod"])
    error_message = "One boundary per environment (CR-4)."
  }

  assert {
    condition     = length(module.account_trail) == 1 && length(aws_budgets_budget.dev_account) == 1
    error_message = "Still one account trail and one account budget (01 A-12, CR-3 §2.1)."
  }

  assert {
    condition     = module.network.vpc_cidr == "10.40.0.0/16" && toset(keys(module.network.environments)) == toset(["dev", "staging", "prod"])
    error_message = "One VPC for the account, with subnets for dev, staging and prod (CR-4, CR-5)."
  }

  assert {
    condition     = length(module.network.environments["prod"].private_subnet_ids) == 2
    error_message = "Each environment has two private subnets (01 §3)."
  }
}

run "legacy_account_has_staging_and_prod_roles" {
  command = plan

  override_resource {
    target          = aws_iam_policy.boundary["staging"]
    override_during = plan
    values          = { arn = "arn:aws:iam::111122223333:policy/sabeel-boundary-staging" }
  }

  override_resource {
    target          = aws_iam_policy.boundary["prod"]
    override_during = plan
    values          = { arn = "arn:aws:iam::111122223333:policy/sabeel-boundary-prod" }
  }

  variables {
    environment = "legacy"
  }

  assert {
    condition     = length(module.account_trail) == 0 && length(aws_budgets_budget.dev_account) == 0
    error_message = "The legacy account's trail belongs to the prod root, its budgets to the env roots."
  }

  assert {
    condition     = toset(keys(aws_iam_role.deploy)) == toset(["staging", "prod"])
    error_message = "The legacy account gets ci-apply-staging and ci-apply-prod (01 §8.1)."
  }

  assert {
    condition     = aws_iam_role.deploy["prod"].name == "sabeel-ci-apply-prod" && aws_iam_role.deploy["staging"].name == "sabeel-ci-apply-staging"
    error_message = "Role names follow 01 §8.1."
  }

  assert {
    condition = alltrue([
      for s in data.aws_iam_policy_document.deploy_trust["prod"].statement : anytrue([
        for c in s.condition : c.variable == "token.actions.githubusercontent.com:sub" &&
        c.values == tolist(["repo:Saher-Anwar@77479135/Sabeel-V2@1484747686:environment:production"])
      ])
    ])
    error_message = "ci-apply-prod trusts only the `production` environment, which has required reviewers (ADR-09, P3-12)."
  }

  assert {
    condition     = length(aws_budgets_budget.dev_account) == 0
    error_message = "Legacy budgets are per environment (envs/staging, envs/prod), not here."
  }

  assert {
    condition     = alltrue([for e, r in aws_iam_role.deploy : r.permissions_boundary == aws_iam_policy.boundary[e].arn])
    error_message = "Every deploy role carries its environment boundary."
  }

  assert {
    condition     = toset([for e, p in aws_iam_policy.boundary : p.name]) == toset(["sabeel-boundary-staging", "sabeel-boundary-prod"])
    error_message = "One boundary per environment."
  }

  assert {
    condition     = toset(keys(module.network.environments)) == toset(["staging", "prod"])
    error_message = "The legacy account's VPC has staging and prod subnets only (CR-5)."
  }
}

run "plan_role_trusts_pull_requests_and_main_only" {
  command = plan

  variables {
    environment = "dev"
  }

  assert {
    condition = alltrue([
      for s in data.aws_iam_policy_document.plan_trust.statement : anytrue([
        for c in s.condition : c.variable == "token.actions.githubusercontent.com:sub" &&
        toset(c.values) == toset(["repo:Saher-Anwar@77479135/Sabeel-V2@1484747686:pull_request", "repo:Saher-Anwar@77479135/Sabeel-V2@1484747686:ref:refs/heads/main"])
      ])
    ])
    error_message = "ci-plan trusts pull requests and main of this repo only."
  }

  assert {
    condition = alltrue([
      for s in data.aws_iam_policy_document.plan_trust.statement : anytrue([
        for c in s.condition : c.variable == "token.actions.githubusercontent.com:aud" && c.values == tolist(["sts.amazonaws.com"])
      ])
    ])
    error_message = "The OIDC audience must be sts.amazonaws.com."
  }
}

run "account_guardrails" {
  command = plan

  variables {
    environment = "dev"
  }

  assert {
    condition = (
      aws_s3_account_public_access_block.main.block_public_acls &&
      aws_s3_account_public_access_block.main.ignore_public_acls &&
      !aws_s3_account_public_access_block.main.block_public_policy &&
      !aws_s3_account_public_access_block.main.restrict_public_buckets
    )
    error_message = "Account-level BPA blocks ACLs only (01 §8.3)."
  }

  assert {
    condition     = aws_ebs_encryption_by_default.main.enabled
    error_message = "EBS default encryption is on (01 §8.3)."
  }

  assert {
    condition     = aws_accessanalyzer_analyzer.account.type == "ACCOUNT"
    error_message = "An account Access Analyzer exists (01 §8.3)."
  }

  assert {
    condition     = one(aws_iam_openid_connect_provider.github.client_id_list) == "sts.amazonaws.com"
    error_message = "The GitHub OIDC provider is for STS."
  }
}

run "guard_denies_secret_values_and_private_objects" {
  command = plan

  variables {
    environment = "legacy"
  }

  assert {
    condition = anytrue([
      for s in data.aws_iam_policy_document.guard.statement :
      s.effect == "Deny" && contains(s.actions, "secretsmanager:GetSecretValue")
    ])
    error_message = "CI roles must be denied GetSecretValue (01 §8.1)."
  }

  assert {
    condition = anytrue([
      for s in data.aws_iam_policy_document.guard.statement :
      s.effect == "Deny" && contains(s.actions, "s3:GetObject") && contains(s.resources, "arn:aws:s3:::sabeel-*-private-*/*")
    ])
    error_message = "CI roles must be denied objects in the private buckets (01 §8.1)."
  }
}

run "rejects_unknown_account_kind" {
  command = plan

  variables {
    environment = "staging"
  }

  expect_failures = [var.environment]
}

run "rejects_bad_repository" {
  command = plan

  variables {
    environment       = "dev"
    github_repository = "not a repo"
  }

  expect_failures = [var.github_repository]
}

run "rejects_mutable_oidc_subject" {
  command = plan

  variables {
    environment         = "dev"
    github_oidc_subject = "repo:Saher-Anwar/Sabeel-V2"
  }

  expect_failures = [var.github_oidc_subject]
}

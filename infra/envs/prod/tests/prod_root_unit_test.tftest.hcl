# T-TF-02 (prod root): plan with the committed terraform.tfvars; bounded variables rejected.
mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = {
      account_id = "111122223333"
    }
  }

  mock_data "aws_region" {
    defaults = {
      region = "us-east-1"
    }
  }

  mock_data "aws_vpc" {
    defaults = {
      id = "vpc-0123456789abcdef0"
    }
  }

  mock_data "aws_subnets" {
    defaults = {
      ids = ["subnet-0bbbbbbbbbbbbbbbb", "subnet-0aaaaaaaaaaaaaaaa"]
    }
  }

  mock_data "aws_iam_policy_document" {
    defaults = {
      json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}"
    }
  }

  mock_data "aws_ami" {
    defaults = {
      id = "ami-0123456789abcdef0"
    }
  }

  mock_resource "aws_cloudtrail" {
    override_during = plan
    defaults = {
      arn = "arn:aws:cloudtrail:us-east-1:111122223333:trail/sabeel-trail"
    }
  }

  mock_resource "aws_budgets_budget" {
    override_during = plan
    defaults = {
      arn = "arn:aws:budgets::111122223333:budget/sabeel"
    }
  }
}

run "prod_tfvars_plan" {
  command = plan

  assert {
    condition     = output.database.identifier == "sabeel-prod-db" && var.db_instance_class == "db.t4g.small" && var.db_multi_az == true
    error_message = "prod: sabeel-prod-db on db.t4g.small, multi_az = true (ADR-05)."
  }

  assert {
    condition     = tolist(local.deployer_arns) == tolist(["arn:aws:iam::111122223333:role/sabeel-ci-apply-prod"])
    error_message = "Only the prod deploy role may create RDS grants on the data key (CR-3 §2.2, M1-12)."
  }

  assert {
    condition     = output.name_prefix == "sabeel-prod-"
    error_message = "Names are sabeel-prod- (00 Canonical names)."
  }

  assert {
    condition     = output.budget_name == "sabeel-prod-monthly-cost" && var.budget_limit_usd == 130
    error_message = "T-NFR-11: prod has its budget."
  }

  assert {
    condition     = output.trail_arn == null
    error_message = "In the dev account prod has no trail: the bootstrap has the account's one trail (CR-4)."
  }

  assert {
    condition     = output.secret_names["stripe/org-key-api"] == "sabeel/prod/stripe/org-key-api"
    error_message = "Secrets live under sabeel/prod/ (ADR-14)."
  }

  assert {
    condition     = output.vpc_id == "vpc-0123456789abcdef0" && output.private_subnet_ids == tolist(["subnet-0aaaaaaaaaaaaaaaa", "subnet-0bbbbbbbbbbbbbbbb"])
    error_message = "The root uses the account VPC and its environment's subnets, and builds no network (CR-5)."
  }
}

run "prod_owns_the_legacy_account_trail" {
  command = plan

  variables {
    create_account_trail = true
  }

  assert {
    condition     = output.trail_arn != null
    error_message = "In the legacy account prod owns the account trail (01 A-12)."
  }
}

run "rejects_dev_in_shared_root" {
  command = plan

  variables {
    environment = "dev"
  }

  expect_failures = [var.environment]
}

run "rejects_unknown_environment" {
  command = plan

  variables {
    environment = "qa"
  }

  expect_failures = [var.environment]
}

run "rejects_zero_budget" {
  command = plan

  variables {
    budget_limit_usd = 0
  }

  expect_failures = [var.budget_limit_usd]
}


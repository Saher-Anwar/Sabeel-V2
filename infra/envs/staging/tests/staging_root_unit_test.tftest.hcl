# T-TF-02 (staging root): plan with the committed terraform.tfvars; bounded variables rejected.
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

run "staging_tfvars_plan" {
  command = plan

  assert {
    condition     = output.database.identifier == "sabeel-staging-db" && var.db_instance_class == "db.t4g.micro" && var.db_multi_az == false
    error_message = "staging: sabeel-staging-db on db.t4g.micro, multi_az = false (ADR-05)."
  }

  assert {
    condition     = tolist(local.deployer_arns) == tolist(["arn:aws:iam::111122223333:role/sabeel-ci-apply-staging"])
    error_message = "Only the staging deploy role may create RDS grants on the data key (CR-3 §2.2, M1-12)."
  }

  assert {
    condition     = output.name_prefix == "sabeel-staging-"
    error_message = "Names are sabeel-staging- (00 Canonical names)."
  }

  assert {
    condition     = output.budget_name == "sabeel-staging-monthly-cost" && var.budget_limit_usd == 37
    error_message = "T-NFR-11: staging has its budget."
  }

  assert {
    condition     = output.trail_arn == null
    error_message = "staging does not create a second account trail (01 A-12)."
  }

  assert {
    condition     = output.secret_names["stripe/org-key-api"] == "sabeel/staging/stripe/org-key-api"
    error_message = "Secrets live under sabeel/staging/ (ADR-14)."
  }

  assert {
    condition     = output.vpc_id == "vpc-0123456789abcdef0" && output.private_subnet_ids == tolist(["subnet-0aaaaaaaaaaaaaaaa", "subnet-0bbbbbbbbbbbbbbbb"])
    error_message = "The root uses the account VPC and its environment's subnets, and builds no network (CR-5)."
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


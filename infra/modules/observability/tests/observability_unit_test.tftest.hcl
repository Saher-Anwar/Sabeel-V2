# T-TF-01 (observability part 1) and T-NFR-11: two CMK-encrypted topics, Sev1 email only, a budget with
# 80 % and 100 % alerts.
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

  mock_resource "aws_sns_topic" {
    defaults = {
      arn = "arn:aws:sns:us-east-1:111122223333:sabeel-prod-ops"
    }
  }
}

variables {
  name_prefix = "sabeel-prod-"
  kms_key_arn = "arn:aws:kms:us-east-1:111122223333:key/00000000-0000-0000-0000-000000000000"
  budget      = { limit_usd = 130, environment_tag = "prod" }
}

run "topics_are_named_and_encrypted" {
  command = plan

  assert {
    condition     = toset([for t in aws_sns_topic.main : t.name]) == toset(["sabeel-prod-ops-critical", "sabeel-prod-ops-warning"])
    error_message = "Topics must be sabeel-<env>-ops-critical and -ops-warning (00 Canonical names)."
  }

  assert {
    condition     = alltrue([for t in aws_sns_topic.main : t.kms_master_key_id == var.kms_key_arn])
    error_message = "Topics must use the environment CMK (01 A-10, 04 O-5)."
  }

  assert {
    condition     = length(aws_sns_topic_subscription.critical_email) == 0
    error_message = "No subscription without alarm_emails (dev, CR-3)."
  }
}

run "t_nfr_11_budget_alerts_at_80_and_100_percent" {
  command = plan

  assert {
    condition     = aws_budgets_budget.main[0].limit_amount == "130.00" && aws_budgets_budget.main[0].time_unit == "MONTHLY"
    error_message = "The budget must be monthly at the given limit."
  }

  assert {
    condition     = toset([for n in aws_budgets_budget.main[0].notification : n.threshold]) == toset([80, 100])
    error_message = "T-NFR-11: alerts at 80 % and 100 %."
  }

  assert {
    condition = alltrue([
      for n in aws_budgets_budget.main[0].notification :
      n.threshold_type == "PERCENTAGE" && n.notification_type == "ACTUAL" && length(n.subscriber_sns_topic_arns) == 1
    ])
    error_message = "Each alert is an actual-cost percentage alert to one topic."
  }

  assert {
    condition     = one(aws_budgets_budget.main[0].cost_filter).values == tolist(["user:Environment$prod"])
    error_message = "The budget is filtered by the Environment cost-allocation tag (01 §7)."
  }
}

run "critical_email_subscriptions_only" {
  command = plan

  variables {
    alarm_emails = ["admin@example.org"]
  }

  assert {
    condition     = length(aws_sns_topic_subscription.critical_email) == 1 && aws_sns_topic_subscription.critical_email[0].protocol == "email"
    error_message = "One email subscription per address on ops-critical (04 O-9)."
  }
}

run "no_budget_when_null" {
  command = plan

  variables {
    budget = null
  }

  assert {
    condition     = length(aws_budgets_budget.main) == 0
    error_message = "budget = null creates no budget."
  }
}

run "rejects_bad_budget" {
  command = plan

  variables {
    budget = { limit_usd = 0, environment_tag = "qa" }
  }

  expect_failures = [var.budget]
}

run "rejects_bad_prefix" {
  command = plan

  variables {
    name_prefix = "prod-"
  }

  expect_failures = [var.name_prefix]
}

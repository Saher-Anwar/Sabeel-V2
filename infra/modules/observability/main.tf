data "aws_caller_identity" "current" {}

resource "aws_sns_topic" "main" {
  for_each = local.topics

  name              = "${var.name_prefix}${each.key}"
  kms_master_key_id = var.kms_key_arn
  tags              = var.tags
}

data "aws_iam_policy_document" "topic" {
  for_each = local.topics

  statement {
    sid       = "CloudWatchAlarmsPublish"
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.main[each.key].arn]

    principals {
      type        = "Service"
      identifiers = ["cloudwatch.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }
  }

  statement {
    sid       = "BudgetsPublish"
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.main[each.key].arn]

    principals {
      type        = "Service"
      identifiers = ["budgets.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }
  }

  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.main[each.key].arn]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_sns_topic_policy" "main" {
  for_each = local.topics

  arn    = aws_sns_topic.main[each.key].arn
  policy = data.aws_iam_policy_document.topic[each.key].json
}

# Email backup for Sev1 only (04 O-9). count, not for_each: the list is sensitive and its length is not.
resource "aws_sns_topic_subscription" "critical_email" {
  count = nonsensitive(length(var.alarm_emails))

  topic_arn = aws_sns_topic.main["ops-critical"].arn
  protocol  = "email"
  endpoint  = var.alarm_emails[count.index]
}

resource "aws_budgets_budget" "main" {
  count = var.budget == null ? 0 : 1

  name         = "${var.name_prefix}monthly-cost"
  budget_type  = "COST"
  limit_amount = format("%.2f", var.budget.limit_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  cost_filter {
    name   = "TagKeyValue"
    values = [format("user:Environment$%s", var.budget.environment_tag)]
  }

  dynamic "notification" {
    for_each = local.budget_thresholds

    content {
      comparison_operator       = "GREATER_THAN"
      notification_type         = "ACTUAL"
      threshold                 = tonumber(notification.key)
      threshold_type            = "PERCENTAGE"
      subscriber_sns_topic_arns = [aws_sns_topic.main[notification.value].arn]
    }
  }

  tags = var.tags

  depends_on = [aws_sns_topic_policy.main]
}

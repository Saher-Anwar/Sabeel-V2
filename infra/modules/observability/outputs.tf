output "budget_name" {
  description = "Name of the environment budget, or null when none is created."
  value       = try(aws_budgets_budget.main[0].name, null)
}

output "topic_arns" {
  description = "SNS topic ARNs keyed ops-critical and ops-warning (alarm and OK actions, 04 O-5)."
  value       = { for k, t in aws_sns_topic.main : k => t.arn }
}

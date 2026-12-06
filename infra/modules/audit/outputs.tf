output "bucket_arn" {
  description = "ARN of the audit bucket."
  value       = module.bucket.arn
}

output "bucket_name" {
  description = "Name of the audit bucket."
  value       = module.bucket.id
}

output "log_group_name" {
  description = "CloudWatch Logs copy of the trail (secret-access metric filter, 04 §2.4)."
  value       = aws_cloudwatch_log_group.trail.name
}

output "trail_arn" {
  description = "ARN of the trail."
  value       = aws_cloudtrail.main.arn
}

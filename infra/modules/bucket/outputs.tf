output "arn" {
  description = "ARN of the bucket."
  value       = local.bucket.arn
}

output "id" {
  description = "Name of the bucket."
  value       = local.bucket.id
}

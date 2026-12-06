locals {
  bucket = var.protect ? aws_s3_bucket.protected[0] : aws_s3_bucket.unprotected[0]
}

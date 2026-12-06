locals {
  identifier = "${var.name_prefix}db"

  # Major version only: RDS starts on its default minor and upgrades minors in the maintenance window.
  engine_major = "18"

  # Exported to CloudWatch Logs. The log groups are created here first, so they get a retention (01 A-17).
  log_exports = ["postgresql", "upgrade"]

  instance = var.protect ? aws_db_instance.protected[0] : aws_db_instance.unprotected[0]
}

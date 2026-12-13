# RDS PostgreSQL 18 (ADR-05, 01 §7): isolated subnets, sg-db, TLS only, IAM auth, data CMK, managed
# master secret (break-glass only, 01 A-6), PITR and Database Insights Standard.
resource "aws_db_subnet_group" "main" {
  name        = local.identifier
  description = "Isolated subnets of ${var.name_prefix} (01 §3, CR-5)"
  subnet_ids  = var.subnet_ids
  tags        = var.tags
}

resource "aws_db_parameter_group" "main" {
  name        = local.identifier
  family      = "postgres${local.engine_major}"
  description = "PostgreSQL ${local.engine_major} parameters of ${var.name_prefix} (01 §7, §8.3)"
  tags        = var.tags

  # 01 §8.3: TLS only; clients connect with verify-full. 1 is already the PostgreSQL 18 default, which
  # RDS reports as pending-reboot: declared the same way, so the plan shows no perpetual change.
  parameter {
    name         = "rds.force_ssl"
    value        = "1"
    apply_method = "pending-reboot"
  }

  # Logs hold no values, which may be PII (04 §2.2): no bind values, no DML text, and terse errors
  # (no DETAIL such as "Key (email)=(…) already exists"). Slow-query durations serve the 05 index review.
  parameter {
    name  = "log_error_verbosity"
    value = "terse"
  }

  parameter {
    name  = "log_min_duration_statement"
    value = "1000"
  }

  parameter {
    name  = "log_statement"
    value = "ddl"
  }

  parameter {
    name  = "log_parameter_max_length"
    value = "0"
  }

  parameter {
    name  = "log_parameter_max_length_on_error"
    value = "0"
  }

  parameter {
    name  = "log_connections"
    value = "receipt,authentication,authorization" # a list on PostgreSQL 18; the old "on"
  }

  parameter {
    name  = "log_disconnections"
    value = "1"
  }
}

# sg-db (01 §3): TCP 5432 from the app functions' groups only, and no egress rule.
resource "aws_security_group" "db" {
  name        = "${local.identifier}-sg"
  description = "sg-db: PostgreSQL from the app functions only" # EC2 accepts ASCII only
  vpc_id      = var.vpc_id
  tags        = merge(var.tags, { Name = "${local.identifier}-sg" })
}

resource "aws_vpc_security_group_ingress_rule" "clients" {
  for_each = var.client_security_group_ids

  security_group_id            = aws_security_group.db.id
  description                  = "PostgreSQL from ${each.key}"
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
  referenced_security_group_id = each.value
  tags                         = var.tags
}

resource "aws_cloudwatch_log_group" "exports" {
  #checkov:skip=CKV_AWS_158:Log groups use the service-owned key, not a CMK (01 A-10).
  #checkov:skip=CKV_AWS_338:Retention is at most 30 days by design to bound PII retention (01 A-17).
  for_each = toset(local.log_exports)

  name              = "/aws/rds/instance/${local.identifier}/${each.key}"
  retention_in_days = var.log_retention_days
  tags              = var.tags
}

# Two resources because prevent_destroy cannot take a variable (01 §10, CR-3). Keep both blocks
# identical apart from the protection settings and the lifecycle.
resource "aws_db_instance" "protected" {
  #checkov:skip=CKV_AWS_118:No Enhanced Monitoring: CloudWatch Database Insights Standard mode is the design's monitoring (01 §7).
  #checkov:skip=CKV_AWS_157:Multi-AZ is a variable: prod only; staging single-AZ for cost (ADR-05).
  count = var.protect ? 1 : 0

  identifier     = local.identifier
  engine         = "postgres"
  engine_version = local.engine_major
  instance_class = var.instance_class
  multi_az       = var.multi_az
  db_name        = "sabeel"
  port           = 5432

  username                            = "sabeel_admin"
  manage_master_user_password         = true # Secrets Manager rds!db-…, break-glass only (01 A-6)
  iam_database_authentication_enabled = true

  storage_type          = "gp3"
  allocated_storage     = 20
  max_allocated_storage = 100
  storage_encrypted     = true
  kms_key_id            = var.kms_key_arn

  db_subnet_group_name   = aws_db_subnet_group.main.name
  vpc_security_group_ids = [aws_security_group.db.id]
  publicly_accessible    = false
  parameter_group_name   = aws_db_parameter_group.main.name
  ca_cert_identifier     = "rds-ca-rsa2048-g1"

  backup_retention_period    = var.backup_retention_days
  backup_window              = "06:00-06:30" # UTC: 02:00-02:30 Halifax (AST)
  maintenance_window         = "sun:06:30-sun:07:30"
  copy_tags_to_snapshot      = true
  delete_automated_backups   = false
  auto_minor_version_upgrade = true

  database_insights_mode                = "standard"
  performance_insights_enabled          = true
  performance_insights_retention_period = 7 # the free tier of Standard mode
  performance_insights_kms_key_id       = var.kms_key_arn
  enabled_cloudwatch_logs_exports       = local.log_exports

  deletion_protection       = true
  skip_final_snapshot       = false
  final_snapshot_identifier = "${local.identifier}-final"

  tags = var.tags

  depends_on = [aws_cloudwatch_log_group.exports]

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_db_instance" "unprotected" {
  #checkov:skip=CKV_AWS_118:No Enhanced Monitoring: CloudWatch Database Insights Standard mode is the design's monitoring (01 §7).
  #checkov:skip=CKV_AWS_157:Multi-AZ is a variable: prod only; dev stacks single-AZ (CR-3 §2.1).
  #checkov:skip=CKV_AWS_293:Dev stacks are disposable, synthetic data only (CR-3 §2.1): no deletion protection.
  count = var.protect ? 0 : 1

  identifier     = local.identifier
  engine         = "postgres"
  engine_version = local.engine_major
  instance_class = var.instance_class
  multi_az       = var.multi_az
  db_name        = "sabeel"
  port           = 5432

  username                            = "sabeel_admin"
  manage_master_user_password         = true # Secrets Manager rds!db-…, break-glass only (01 A-6)
  iam_database_authentication_enabled = true

  storage_type          = "gp3"
  allocated_storage     = 20
  max_allocated_storage = 100
  storage_encrypted     = true
  kms_key_id            = var.kms_key_arn

  db_subnet_group_name   = aws_db_subnet_group.main.name
  vpc_security_group_ids = [aws_security_group.db.id]
  publicly_accessible    = false
  parameter_group_name   = aws_db_parameter_group.main.name
  ca_cert_identifier     = "rds-ca-rsa2048-g1"

  backup_retention_period    = var.backup_retention_days
  backup_window              = "06:00-06:30" # UTC: 02:00-02:30 Halifax (AST)
  maintenance_window         = "sun:06:30-sun:07:30"
  copy_tags_to_snapshot      = true
  delete_automated_backups   = true # disposable stack (CR-3 §2.1)
  auto_minor_version_upgrade = true

  database_insights_mode                = "standard"
  performance_insights_enabled          = true
  performance_insights_retention_period = 7 # the free tier of Standard mode
  performance_insights_kms_key_id       = var.kms_key_arn
  enabled_cloudwatch_logs_exports       = local.log_exports

  deletion_protection = false
  skip_final_snapshot = true

  tags = var.tags

  depends_on = [aws_cloudwatch_log_group.exports]
}

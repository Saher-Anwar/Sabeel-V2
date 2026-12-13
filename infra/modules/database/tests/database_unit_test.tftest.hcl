# T-TF-01 (database): RDS PostgreSQL 18 per ADR-05 and 01 §7: isolated subnets, sg-db, TLS only, IAM auth,
# data CMK, managed master secret, PITR, Database Insights Standard, protect flag (01 §10, CR-3).
mock_provider "aws" {
  mock_resource "aws_security_group" {
    override_during = plan
    defaults = {
      id = "sg-0dbdbdbdbdbdbdbdb"
    }
  }
}

variables {
  name_prefix           = "sabeel-prod-"
  vpc_id                = "vpc-0123456789abcdef0"
  subnet_ids            = ["subnet-0aaaaaaaaaaaaaaaa", "subnet-0bbbbbbbbbbbbbbbb"]
  kms_key_arn           = "arn:aws:kms:us-east-1:111122223333:key/00000000-0000-0000-0000-000000000000"
  instance_class        = "db.t4g.small"
  multi_az              = true
  backup_retention_days = 14
  protect               = true
  tags                  = { Component = "data", DataClass = "pii-minor" }
}

run "prod_instance_is_protected_encrypted_and_private" {
  command = plan

  assert {
    condition     = length(aws_db_instance.protected) == 1 && length(aws_db_instance.unprotected) == 0
    error_message = "protect = true must select the prevent_destroy instance only."
  }

  assert {
    condition = alltrue([
      aws_db_instance.protected[0].deletion_protection,
      !aws_db_instance.protected[0].skip_final_snapshot,
      aws_db_instance.protected[0].final_snapshot_identifier == "sabeel-prod-db-final",
      !aws_db_instance.protected[0].delete_automated_backups,
    ])
    error_message = "A protected instance has deletion protection, a final snapshot and keeps its backups (01 §10)."
  }

  assert {
    condition = alltrue([
      aws_db_instance.protected[0].identifier == "sabeel-prod-db",
      aws_db_instance.protected[0].engine == "postgres",
      aws_db_instance.protected[0].engine_version == "18",
      aws_db_instance.protected[0].instance_class == "db.t4g.small",
      aws_db_instance.protected[0].multi_az,
    ])
    error_message = "PostgreSQL 18 on the given class, Multi-AZ when asked (ADR-05)."
  }

  assert {
    condition = alltrue([
      aws_db_instance.protected[0].storage_encrypted,
      aws_db_instance.protected[0].kms_key_id == var.kms_key_arn,
      aws_db_instance.protected[0].performance_insights_kms_key_id == var.kms_key_arn,
    ])
    error_message = "Storage and Performance Insights are encrypted with the data CMK (01 A-10)."
  }

  assert {
    condition = alltrue([
      aws_db_instance.protected[0].iam_database_authentication_enabled,
      aws_db_instance.protected[0].manage_master_user_password,
      aws_db_instance.protected[0].password == null,
    ])
    error_message = "IAM auth and an RDS-managed master secret; no password in Terraform (01 A-6, §10)."
  }

  assert {
    condition = alltrue([
      !aws_db_instance.protected[0].publicly_accessible,
      aws_db_instance.protected[0].db_subnet_group_name == "sabeel-prod-db",
      aws_db_subnet_group.main.subnet_ids == toset(var.subnet_ids),
    ])
    error_message = "The instance is private, in the environment's isolated subnets (01 §3)."
  }

  assert {
    condition = alltrue([
      aws_db_instance.protected[0].storage_type == "gp3",
      aws_db_instance.protected[0].allocated_storage == 20,
      aws_db_instance.protected[0].max_allocated_storage == 100,
    ])
    error_message = "gp3, 20 GB autoscaling to 100 GB (01 §7)."
  }

  assert {
    condition = alltrue([
      aws_db_instance.protected[0].backup_retention_period == 14,
      aws_db_instance.protected[0].copy_tags_to_snapshot,
      aws_db_instance.protected[0].auto_minor_version_upgrade,
    ])
    error_message = "14-day PITR (ADR-05), tagged snapshots, minor upgrades."
  }

  assert {
    condition = alltrue([
      aws_db_instance.protected[0].database_insights_mode == "standard",
      aws_db_instance.protected[0].performance_insights_enabled,
      aws_db_instance.protected[0].performance_insights_retention_period == 7,
    ])
    error_message = "CloudWatch Database Insights Standard mode (01 §7)."
  }

  assert {
    condition     = aws_db_instance.protected[0].tags["DataClass"] == "pii-minor"
    error_message = "Tags must be passed through."
  }
}

run "tls_is_forced_and_logs_hold_no_values" {
  command = plan

  assert {
    condition     = aws_db_parameter_group.main.family == "postgres18"
    error_message = "The parameter group family matches PostgreSQL 18."
  }

  assert {
    condition     = anytrue([for p in aws_db_parameter_group.main.parameter : p.name == "rds.force_ssl" && p.value == "1"])
    error_message = "rds.force_ssl = 1 (01 §8.3)."
  }

  assert {
    condition = alltrue([
      anytrue([for p in aws_db_parameter_group.main.parameter : p.name == "log_parameter_max_length" && p.value == "0"]),
      anytrue([for p in aws_db_parameter_group.main.parameter : p.name == "log_parameter_max_length_on_error" && p.value == "0"]),
      anytrue([for p in aws_db_parameter_group.main.parameter : p.name == "log_statement" && p.value == "ddl"]),
      anytrue([for p in aws_db_parameter_group.main.parameter : p.name == "log_error_verbosity" && p.value == "terse"]),
    ])
    error_message = "Logs never hold bind values, DML statements or error details with row values (04 §2.2)."
  }

  assert {
    condition     = anytrue([for p in aws_db_parameter_group.main.parameter : p.name == "log_connections" && p.value == "receipt,authentication,authorization"])
    error_message = "log_connections is a list on PostgreSQL 18: receipt,authentication,authorization."
  }

  assert {
    condition = alltrue([
      for e in ["postgresql", "upgrade"] :
      aws_cloudwatch_log_group.exports[e].name == "/aws/rds/instance/sabeel-prod-db/${e}" &&
      aws_cloudwatch_log_group.exports[e].retention_in_days == 30
    ])
    error_message = "Exported log groups are created with a retention of at most 30 days (01 A-17)."
  }

  assert {
    condition     = toset(aws_db_instance.protected[0].enabled_cloudwatch_logs_exports) == toset(["postgresql", "upgrade"])
    error_message = "The postgresql and upgrade logs are exported."
  }
}

run "sg_db_admits_only_the_app_security_groups" {
  command = plan

  variables {
    client_security_group_ids = { api = "sg-0aaaaaaaaaaaaaaaa", migrate = "sg-0bbbbbbbbbbbbbbbb" }
  }

  assert {
    condition     = length(aws_vpc_security_group_ingress_rule.clients) == 2
    error_message = "One ingress rule per app security group."
  }

  assert {
    condition = alltrue([
      for k, r in aws_vpc_security_group_ingress_rule.clients :
      r.ip_protocol == "tcp" && r.from_port == 5432 && r.to_port == 5432 &&
      r.referenced_security_group_id == var.client_security_group_ids[k] && r.cidr_ipv4 == null && r.cidr_ipv6 == null
    ])
    error_message = "Ingress is TCP 5432 from the app security groups only, never from a CIDR (01 §3)."
  }

  assert {
    condition     = can(regex("^[[:ascii:]]*$", aws_security_group.db.description))
    error_message = "EC2 rejects a security group description beyond ASCII (found by the first dev apply)."
  }

  assert {
    condition     = aws_security_group.db.vpc_id == var.vpc_id && length(aws_security_group.db.ingress) == 0
    error_message = "sg-db has no inline rules: only the rules above."
  }

  assert {
    condition     = aws_db_instance.protected[0].vpc_security_group_ids == toset([aws_security_group.db.id])
    error_message = "The instance uses sg-db only."
  }
}

run "no_clients_means_no_ingress" {
  command = plan

  assert {
    condition     = length(aws_vpc_security_group_ingress_rule.clients) == 0
    error_message = "Until the functions exist (M3), nothing may reach the database."
  }
}

run "dev_instance_is_disposable" {
  command = plan

  variables {
    name_prefix           = "sabeel-dev-alice-"
    instance_class        = "db.t4g.micro"
    multi_az              = false
    backup_retention_days = 1
    protect               = false
  }

  assert {
    condition     = length(aws_db_instance.protected) == 0 && length(aws_db_instance.unprotected) == 1
    error_message = "protect = false must select the disposable instance."
  }

  assert {
    condition = alltrue([
      !aws_db_instance.unprotected[0].deletion_protection,
      aws_db_instance.unprotected[0].skip_final_snapshot,
      aws_db_instance.unprotected[0].delete_automated_backups,
      !aws_db_instance.unprotected[0].multi_az,
      aws_db_instance.unprotected[0].backup_retention_period == 1,
      aws_db_instance.unprotected[0].identifier == "sabeel-dev-alice-db",
    ])
    error_message = "Dev stacks: no deletion protection, no final snapshot, single-AZ, 1-day backups (CR-3 §2.1)."
  }

  assert {
    condition = alltrue([
      aws_db_instance.unprotected[0].storage_encrypted,
      aws_db_instance.unprotected[0].iam_database_authentication_enabled,
      !aws_db_instance.unprotected[0].publicly_accessible,
    ])
    error_message = "Dev stacks are encrypted, IAM-authenticated and private like the others."
  }
}

run "rejects_unknown_instance_class" {
  command = plan

  variables {
    instance_class = "db.r7g.large"
  }

  expect_failures = [var.instance_class]
}

run "rejects_backups_off" {
  command = plan

  variables {
    backup_retention_days = 0
  }

  expect_failures = [var.backup_retention_days]
}

run "rejects_a_single_subnet" {
  command = plan

  variables {
    subnet_ids = ["subnet-0aaaaaaaaaaaaaaaa"]
  }

  expect_failures = [var.subnet_ids]
}

run "rejects_cidr_shaped_clients" {
  command = plan

  variables {
    client_security_group_ids = { api = "10.40.18.0/24" }
  }

  expect_failures = [var.client_security_group_ids]
}

run "rejects_foreign_name_prefix" {
  command = plan

  variables {
    name_prefix = "legacy-"
  }

  expect_failures = [var.name_prefix]
}

run "rejects_long_log_retention" {
  command = plan

  variables {
    log_retention_days = 90
  }

  expect_failures = [var.log_retention_days]
}

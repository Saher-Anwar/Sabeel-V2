# Prod (01 §3, §7, A-8): differences from staging live only here (01 §10).
environment          = "prod"
create_account_trail = false # the dev account has its trail in its bootstrap; true in the legacy account (CR-4)

# Share of the $166.67/month AWS credit by environment cost (08 §1: prod $126.71 of $162.66 AWS
# platform), rounded up. Owner to confirm (01 §7, 08 CR-1).
budget_limit_usd = 130

# ADR-05: prod fails over to a standby in the second AZ.
db_instance_class = "db.t4g.small"
db_multi_az       = true

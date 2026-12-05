# Prod (01 §3, §7, A-8): differences from staging live only here (01 §10).
environment             = "prod"
vpc_cidr                = "10.40.0.0/20"
nat_type                = "gateway"
flow_log_retention_days = 30
create_account_trail    = false # the dev account has its trail in its bootstrap; true in the legacy account (CR-4)

# Share of the $166.67/month AWS credit by environment cost (08 §1: prod $126.71 of $162.66 AWS
# platform), rounded up. Owner to confirm (01 §7, 08 CR-1).
budget_limit_usd = 130

# Staging (01 §3, §7, A-8): differences from prod live only here (01 §10).
environment          = "staging"
create_account_trail = false # the account trail is owned by envs/prod

# Share of the $166.67/month AWS credit by environment cost (08 §1: staging $35.95 of $162.66 AWS
# platform), rounded up. Owner to confirm (01 §7, 08 CR-1).
budget_limit_usd = 37

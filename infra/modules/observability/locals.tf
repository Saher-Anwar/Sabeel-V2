locals {
  # 00 Canonical names; 04 §2.4 severities: Sev1 -> ops-critical, Sev2 -> ops-warning.
  topics = toset(["ops-critical", "ops-warning"])

  # 04 §2.4 "AWS Budgets" row: 80 % -> ops-warning, 100 % -> ops-critical.
  budget_thresholds = {
    "80"  = "ops-warning"
    "100" = "ops-critical"
  }
}

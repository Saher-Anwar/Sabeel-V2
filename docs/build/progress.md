# Phase 3 progress

Milestones and tasks: [backlog.md](backlog.md). Update this table at the end of every milestone (status, branch,
and a short summary of what changed and which tests were added).

Status values: `not started` · `in progress` · `blocked` · `done`.

| Milestone | Status | Branch | Notes |
|---|---|---|---|
| Setup | done | `main` | 2026-12-05: preflight passed (AWS dev account 851725288046, not prod; Stripe test keys only, live keys of the old repo's MCP servers accepted as out of scope by the owner). `.claude/settings.json` + guard hook, `.gitignore`, CLAUDE.md Phase 3 section, backlog, this file |
| M0 Scaffold, tooling & CI | not started | `milestone/m0-scaffold` | |
| M1 Terraform foundation | blocked | `milestone/m1-terraform-foundation` | Needs the G-1 change request (dev environment, `infra/` path) and G-11 (dev Lambda quota 10) |
| M2 Data layer & migrations | not started | `milestone/m2-data-layer` | |
| M3 API skeleton, auth & RBAC | not started | `milestone/m3-api-auth-rbac` | |
| M4 Async backbone | not started | `milestone/m4-async-backbone` | |
| M5 School setup, catalogue & content | not started | `milestone/m5-school-setup` | |
| M6 Enrolment, aid & family records | not started | `milestone/m6-enrolment` | |
| M7 Stripe gateway, secrets & registry | not started | `milestone/m7-stripe-gateway` | |
| M8 Stripe events & reconciliation | not started | `milestone/m8-stripe-events` | |
| M9 Payments I: Checkout & SetupIntent | not started | `milestone/m9-payments-checkout` | |
| M10 Payments II: off-session & subscriptions | not started | `milestone/m10-payments-offsession` | |
| M11 Payments III: receipts, refunds, disputes | not started | `milestone/m11-payments-receipts` | |
| M12 Phase-4 exit documents | not started | `milestone/m12-exit-docs` | |
| M13 Notifications | not started | `milestone/m13-notifications` | |
| M14 Observability, alerts & audit | not started | `milestone/m14-observability` | |
| M15 Retention & privacy | not started | `milestone/m15-retention` | |
| M16 Delivery pipeline & environments | not started | `milestone/m16-delivery` | Staging/prod via CI with approval only (G-9) |
| M17 System, load & security tests | not started | `milestone/m17-system-tests` | |
| M18 Data migration & cutover | not started | `milestone/m18-cutover` | |

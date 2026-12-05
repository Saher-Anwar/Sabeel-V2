# Sabeel platform: as-is system (prod)

## Summary

The Sabeel platform is a single AWS SAM stack, `Membership-Module-Prod-Env` (us-east-1). It serves a Next.js portal hosted on AWS Amplify (`portal.sabeelcenter.ca`) through one public REST API (`prod-users-api`, stage `dev`, 179 methods) and 32 Lambda functions. It covers three business areas, each tied to its own Stripe account:
- **Community and donations** (`stripe-donations`): one-off, recurring and scheduled donations, CRA tax receipts, announcements and polls.
- **Membership** (`stripe-programs`): membership applications and the membership subscription.
- **Weekend/Hafiz school** (`stripe-schools`): applications, financial aid, waitlist and enrollment, attendance, monthly tuition subscriptions and book fees.

Identity is split across three stores, joined only by email:
- a Cognito user pool that is not managed by the stack;
- 16 DynamoDB tables, which hold the roles;
- a PostgreSQL 16 database on RDS (`db.t4g.micro`, single-AZ) used by the school.

There is also an S3 content bucket, an SQS placement queue, three daily EventBridge jobs and SES email. Stripe secret keys are stored KMS-encrypted in DynamoDB and chosen at runtime by an `account_name` string. There are no alarms, tracing or access logs. The Lambda concurrency limit (10) is shared with a test stack and is being hit. AWS credits currently cover the whole bill: about $163/month gross, 73% of it VPC interface endpoints. [CONFIRMED; sources: [01](01-architecture.md) §0–2, [06](06-cost.md) §2, [07](07-requirements.md) NFR] The credits are $2,000 a year [OWNER-CONFIRMED, [08](08-answers.md) Q-27].

Owner answers (2026-11-12) are applied to all docs and tagged [OWNER-CONFIRMED]; two conflict with evidence (08 "Conflicts with evidence"), and the items still open are listed in 08 "Carried into Phase 2".

## Documents

| # | Document | Contents | Issue prefix |
|---|---|---|---|
| 01 | [01-architecture.md](01-architecture.md) | Service map, resource inventory, Lambda inventory, drift, 47 data flows, auth flow | ARC |
| 02 | [02-api-endpoints.md](02-api-endpoints.md) | All 179 deployed methods with handler, auth, request/response, stores; non-HTTP entry points; naming | API |
| 03 | [03-stripe.md](03-stripe.md) | 3 Stripe accounts, catalogue, webhooks, 8 sequence diagrams, touchpoints, source of truth | STR |
| 04 | [04-data-model.md](04-data-model.md) + [04-data-model.dbml](04-data-model.dbml) | RDS schema (from migrations), 16 DynamoDB tables, access patterns, cross-store links, migration history | DM |
| 05 | [05-metrics-notifications.md](05-metrics-notifications.md) | Metrics, alarms (none), every outbound notification and its trigger | MON |
| 06 | [06-cost.md](06-cost.md) | 3 months of AWS cost by service and usage type, drivers, other workloads | COS |
| 07 | [07-requirements.md](07-requirements.md) | Functional requirements traced to endpoints, measured NFRs (30 days), owner-confirmed requirements, core entities, key flows | REQ |
| 08 | [08-answers.md](08-answers.md) | Owner answers, conflicts with evidence, items carried into Phase 2 | – |
| – | [../inputs/rds_schema.sql](../inputs/rds_schema.sql) | `pg_dump` of the schema built from the 24 Alembic migrations on a throwaway DB | – |

Validation (2026-11-12): all 10 Mermaid diagrams render with `@mermaid-js/mermaid-cli`. The DBML compiles with `@dbml/cli dbml2sql` (36 tables). Its 20 RDS tables and their columns, types and nullability match `rds_schema.sql`, and its 16 DynamoDB tables match `dynamodb list-tables` and the 16 `*_TABLE` environment variables read in code. All 179 deployed methods appear in 02, with matching auth type and function. All 742 `file:line` citations resolve to an existing file and line.
Re-validated 2026-11-12 after applying the owner answers: all 10 Mermaid diagrams render (`@mermaid-js/mermaid-cli`; changed: 01 service map, 03 §2.3), the DBML compiles (`@dbml/cli dbml2sql`, 36 tables), and the `file:line` citations added in this pass resolve.

## Top 10 issues

Ranked by severity, then by blast radius. Where several docs describe the same defect, all IDs are listed. The severity is the one now shared by every doc after the review aligned them.

| Rank | Severity | Issue | IDs | Evidence (short) |
|---|---|---|---|---|
| 1 | Critical | Unauthenticated `GET /v1/payment-accounts` and `GET /v1/payment-account/{accountName}` return **decrypted live Stripe secret keys and webhook secrets** for all three accounts; not rotated since [OWNER-CONFIRMED, 08 Q-4] | [ARC-1](01-architecture.md#5-issues), [API-1](02-api-endpoints.md#5-issues), [STR-1](03-stripe.md#7-issues), [DM-1](04-data-model.md#8-issues) | Deployed authorizer NONE (`apigateway get-export`); no admin check in `payment_account/app.py:94-112` |
| 2 | Critical | Any signed-in user can set any user's `role`, including `Admin`, through the Users API (no role or ownership check on any `/v1/users` route) | [API-2](02-api-endpoints.md#5-issues), [ARC-2](01-architecture.md#5-issues) | `user/app.py:82-206` reads no claims; `role` is in the writable fields (`:31`) |
| 3 | Critical | Donations/programs webhook raises on **every** `customer.subscription.updated` (`.get()` on a list); the membership branch swallows errors via `finally: return` | [STR-2](03-stripe.md#7-issues), [DM-6](04-data-model.md#8-issues), [API-10](02-api-endpoints.md#5-issues) | `webhook/app.py:455-457`, `:432-435`; donations 15/15 and programs 7/13 events still pending in Stripe |
| 4 | Critical | School approval charges the book fee and creates the Stripe subscription **before** the RDS commit, with no idempotency key, so a failed commit followed by re-approval double-charges | [DM-2](04-data-model.md#8-issues), [STR-8](03-stripe.md#7-issues), [ARC-10](01-architecture.md#5-issues) | `student_application_service/app.py:1820` (flush), `:1850`, `:1897`, `:1923` (commit) |
| 5 | High | Membership webhook endpoint on `stripe-programs` was **auto-disabled** by Stripe after constant failures (membership state frozen, 71 active membership subscriptions); re-enabled by hand in Nov 2026 with the STR-2 crash unfixed and no alerting | [STR-3](03-stripe.md#7-issues), [MON-3](05-metrics-notifications.md#5-issues), [ARC-7](01-architecture.md#5-issues) | `stripe webhook_endpoints list`: `disabled` 2026-11-11, `enabled` 2026-11-12; cause [OWNER-CONFIRMED, 08 Q-1] |
| 6 | High | Lambda account concurrency limit is **10**, shared by prod and test, and is being hit: 4,524 throttles in 30 days, which explain most of the 1.82% 5xx rate | [REQ-1](07-requirements.md#issues), [ARC-4](01-architecture.md#5-issues) | `lambda get-account-settings` (10); CloudWatch `Throttles`, `5XXError` |
| 7 | High | No idempotency or event de-duplication on money-moving paths: scheduled off-session charges, the tuition scanner, webhook stats and tax receipts | [API-11](02-api-endpoints.md#5-issues), [STR-6](03-stripe.md#7-issues), [STR-9](03-stripe.md#7-issues), [STR-10](03-stripe.md#7-issues), [DM-3](04-data-model.md#8-issues) | No `idempotency_key` in non-test code (grep); `donation_scheduler/app.py:186`; `subscription_scanner/app.py:179-207` |
| 8 | High | Acting identity is taken from the request body or query (cards, billing portal, cancellations, Stripe customer mapping, votes), and `Teacher` passes the school admin check, including role management | [API-3](02-api-endpoints.md#5-issues), [STR-12](03-stripe.md#7-issues), [DM-9](04-data-model.md#8-issues), [API-5](02-api-endpoints.md#5-issues) | `checkout/app.py:245, 288`; `school_models/api_helpers.py:29, 95-102`; `identity_service/app.py:534` |
| 9 | High | No recovery point for DynamoDB: PITR is off on all 16 tables, there are 0 backups, and 15 of the 16 tables have `DeletionPolicy` Delete (payments, subscriptions, receipts) | [ARC-5](01-architecture.md#5-issues), [DM-28](04-data-model.md#8-issues) | `dynamodb describe-continuous-backups`; `template.yaml:1635-2030`; 07 Durability row |
| 10 | High | No alarms, dashboards, API access logs or tracing; email and async failures are only logged, and logs never expire | [MON-1](05-metrics-notifications.md#5-issues), [ARC-8](01-architecture.md#5-issues), [ARC-6](01-architecture.md#5-issues), [MON-4](05-metrics-notifications.md#5-issues) | `cloudwatch describe-alarms` = 0; prod stage has no `accessLogSettings`; 125 log groups with no retention |

Next in line (High): DB master password as a plaintext Lambda environment variable and in `samconfig.toml` ([ARC-3](01-architecture.md#5-issues), [DM-26](04-data-model.md#8-issues)); 100% of spend covered by credits of $2,000/year, below the projected ≈ $2,366/year gross once Horilla runs full months ([COS-1](06-cost.md#issues)); public checkout trusts client-supplied price and account ([STR-11](03-stripe.md#7-issues), [API-6](02-api-endpoints.md#5-issues)).

## Open Questions

Owner answers and read-only checks on 2026-11-12 resolved the earlier 38 combined questions; the details are in [08-answers.md](08-answers.md). What is still open:

| # | Topic | Question | Source |
|---|---|---|---|
| 1 | Stripe | Membership: the owner says it is sold through this app, but Stripe shows 0 programs Checkout completions in ≈30 days and WordPress-form metadata on recent subscriptions (conflict C-1). Resolved for the rebuild 2026-12-04: app only, WordPress form retired | 08 Q-1, P2-2 |
| 2 | Auth | Roles: the owner says only an Admin assigns them; the code lets any signed-in user (and Teacher/Accounting) do it (conflict C-2) | 08 Q-13 |
| 3 | Stripe | Default API version of each account (Dashboard > Workbench) | 08 Q-5 (sub-question) |
| 4 | Ops | Cause of the 41,199-request day and the 2,285-request minute on ClassroomEnrollment (owner suspects start of school, but finds the number odd) | 08 Q-18 |
| 5 | Scope | Are the dev and test environments in scope for documentation and the rebuild? (owner says out of Phase 1 scope; Phase 2 builds prod plus one non-prod environment.) | 08 Q-19 |
| 6 | Auth | Which PreSignUp fields does the portal send, and where? (all three locations stay accepted meanwhile) | 08 Q-23 |
| 7 | Cost | Renewal date and current balance of the $2,000/year AWS credit | 08 Q-27 |

Dropped as unobtainable or without Phase 2 impact: per-route traffic mix, tax receipt stored without its email, Amplify cost per branch (08 §8, "Not carried forward").

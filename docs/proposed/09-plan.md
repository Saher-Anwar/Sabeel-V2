# 09 – Combined plan (target system)

All **[PROPOSED]**. Binding: [00-decisions.md](00-decisions.md) and its "Canonical names". Review changes: [10-review-log.md](10-review-log.md).

## 1. Summary

Sabeel is rebuilt as one Python FastAPI application on AWS Lambda, deployed with Terraform into staging and prod accounts in us-east-1 (08 P2-23). PostgreSQL replaces DynamoDB. There is one school, so the schema has no tenant column (08 P2-7); each Stripe-linked row keeps the account it was created on. Payments use an outbox: state commits first, then a worker calls Stripe with deterministic idempotency keys. Every Stripe account stays in Sabeel's Stripe organization and is reached with two restricted organization keys plus `Stripe-Context`; there is no Connect and no per-account secret. All 51 Phase 1 Critical/High issues are resolved, except COS-1, which the owner accepted (08 P2-11). Prod plus staging costs about $169/mo. The no-Connect question (OQ-5) was answered by the owner on 2026-12-04: org keys and `Stripe-Context` are acceptable (`../current/08-answers.md` P2-1).

Decisions summary (from 00; requirement IDs per row are there):

| # | Decision | Choice | Key reason |
|---|---|---|---|
| 1 | Compute | Lambda (arm64, one zip), SnapStart, HTTP API, one NAT | One platform; Fargate fallback |
| 2 | Framework | FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, Powertools | One stack, SnapStart-safe |
| 3 | Docker | Local dev and CI only; zip artifacts | No registry |
| 4 | Async | SQS (2 FIFO, 3 standard, DLQs), Scheduler, SNS | DLQs; per-object order |
| 5 | Datastore | RDS PG 18 Multi-AZ, PITR, IAM auth; no DynamoDB | Tiny relational data |
| 6 | Stripe access | 2 restricted org keys + `Stripe-Context`; no Connect | No per-account secret |
| 7 | Tenancy | One school, no tenant column; account registry by purpose; 6 account isolation layers | No flow acts on another purpose's account |
| 8 | Auth | Cognito, access tokens, Postgres RBAC with admin-built roles; guests give one-time donations through a public route with a bot check (08 P2-14) | Immediate revocation |
| 9 | Envs, CI | staging + prod as two deployments in the existing AWS account (08 P2-25), changed only by CI; on-demand per-developer dev stacks in a separate dev account (CR-3); us-east-1, no second region (08 P2-23), Terraform, GitHub Actions + OIDC | Per-env names and IAM boundaries |
| 10 | Repo | One repo: app, infra, migrations, tests | One PR per change |
| 11 | Consistency | Row locks, outbox, Stripe keys, event dedup | Money outside transactions |
| 12 | Cutover | Big-bang, rehearsed twice; ETL; lazy Cognito migration | Tiny data, one client |
| 13 | Stripe events | One org thin-event destination, 22 types; 15-min health check | One route for all accounts |
| 14 | Secrets | Secrets Manager: 2 org keys + signing secret + Turnstile secret per env | No secret per account |

## 2. AWS services and architecture

| Services | Why (FR/NFR/issue) |
|---|---|
| API Gateway HTTP API, Cognito, ACM | Entry, JWT, sign-up (FR-1, FR-14, API-2) |
| Lambda: `api`, `worker`, `jobs`, `migrate`, triggers | Compute (REQ-1, ARC-4) |
| RDS PostgreSQL, S3, KMS, Secrets Manager | Data, files, keys (NFR-13, NFR-18, ARC-5) |
| SQS, EventBridge Scheduler, SNS, SES | Async, jobs, alarms, email (ARC-6, MON-1, MON-4) |
| CloudWatch, X-Ray, CloudTrail, Budgets, VPC, NAT | Monitoring, audit, egress (NFR-24, COS-2) |

Not used: DynamoDB, RDS Proxy, Step Functions, EventBridge bus, Fargate, WAF, CloudFront. Main diagram (copied from [01 §2](01-architecture.md#2-container-diagram)):

```mermaid
flowchart LR
  browser["Browser (portal on Amplify)"]
  cft["Cloudflare Turnstile"]
  gha["GitHub Actions"]
  subgraph STRIPE["Stripe organization"]
    sapi["Stripe API (per-account via Stripe-Context)"]
    sdest["Org event destination"]
  end
  subgraph AWS["Existing AWS account, prod deployment, us-east-1"]
    acm["ACM certificate api.(domain)"]
    apigw["API Gateway HTTP API, $default stage, JWT authorizer, throttles"]
    cognito["Cognito user pool (Essentials)"]
    trig["Lambda auth-triggers (outside VPC)"]
    subgraph VPC["VPC (private + isolated subnets)"]
      api["Lambda api, alias live, SnapStart"]
      worker["Lambda worker"]
      jobs["Lambda jobs"]
      migrate["Lambda migrate"]
      nat["NAT Gateway"]
      rds[("RDS PostgreSQL 18, Multi-AZ")]
    end
    qev["SQS stripe-events.fifo + DLQ"]
    qob["SQS outbox.fifo + DLQ"]
    qnt["SQS notifications + DLQ"]
    qse["SQS ses-events + DLQ"]
    qal["SQS ops-alerts + DLQ"]
    sched["EventBridge Scheduler + scheduler-dlq"]
    sm["Secrets Manager (3 Stripe + Turnstile + RDS master)"]
    kms["KMS data key"]
    s3p[("S3 private: aid documents, receipts")]
    s3m[("S3 public-media")]
    s3a[("S3 artifacts: Lambda zips")]
    ses["SES, configuration set sabeel"]
    snse["SNS ses-events"]
    obs["CloudWatch Logs, metrics, alarms + X-Ray"]
    sns["SNS ops-critical, ops-warning"]
    trail["CloudTrail to S3 audit"]
    budget["AWS Budgets"]
  end

  browser -->|"credentials, TOTP via Cognito SRP API"| cognito
  browser -->|"JSON + access token via sync HTTPS"| apigw
  apigw -->|"JWKS via JWT authorizer fetch (cached)"| cognito
  acm -->|"TLS certificate via custom domain"| apigw
  cognito -->|"sign-up attributes via PreSignUp trigger"| trig
  trig -->|"phone filter via ListUsers SDK call"| cognito
  apigw -->|"request + claims via Lambda proxy invoke"| api
  sdest -->|"thin event via signed HTTPS POST"| apigw
  api -->|"SQL via psycopg 3 TLS + IAM token"| rds
  worker -->|"SQL via psycopg 3 TLS + IAM token"| rds
  jobs -->|"SQL via psycopg 3 TLS + IAM token"| rds
  migrate -->|"Alembic DDL via psycopg 3 TLS + IAM token"| rds
  api -->|"event ids via SQS SendMessage"| qev
  api -->|"outbox ids via SQS SendMessage after COMMIT"| qob
  api -->|"notification ids via SQS SendMessage after COMMIT"| qnt
  qev -->|"event ids via FIFO event source mapping"| worker
  qob -->|"outbox ids via FIFO event source mapping"| worker
  qnt -->|"notification ids via SQS event source mapping"| worker
  qse -->|"SES events via SQS event source mapping"| worker
  worker -->|"follow-up outbox ids via SQS SendMessage"| qob
  worker -->|"notification ids via SQS SendMessage"| qnt
  sched -->|"job name + time via Scheduler Lambda invoke"| jobs
  jobs -->|"swept, due and backfilled ids via SQS SendMessage"| qob
  jobs -->|"synthetic GET /v1/health via HTTPS through NAT"| apigw
  api -->|"Checkout, SetupIntent, Customer, Turnstile check via HTTPS through NAT"| nat
  worker -->|"charges, subscriptions, re-fetch via HTTPS through NAT"| nat
  jobs -->|"reconciliation reads via HTTPS through NAT"| nat
  nat -->|"Stripe calls with org key + Stripe-Context via HTTPS"| sapi
  nat -->|"guest token check via HTTPS siteverify"| cft
  browser -->|"guest bot challenge via Turnstile widget"| cft
  api -->|"org-key-api, signing secret, Turnstile secret via GetSecretValue (5 min cache)"| sm
  worker -->|"org-key-worker via GetSecretValue (5 min cache)"| sm
  api -->|"presigned PUT/GET URLs via SigV4 presign"| s3p
  worker -->|"receipt PDFs via S3 PutObject (gateway endpoint)"| s3p
  browser -->|"aid document bytes via presigned HTTPS URL"| s3p
  browser -->|"image upload via presigned PUT, reads via anonymous GET"| s3m
  api -->|"uploads to media copy via S3 SDK (gateway endpoint)"| s3m
  worker -->|"emails, receipt PDFs via SESv2 SendEmail"| ses
  ses -->|"bounce, complaint, reject via configuration-set event destination"| snse
  snse -->|"SES events via SNS subscription"| qse
  kms -->|"data keys via KMS (RDS, S3 private, SNS)"| rds
  api -->|"JSON logs, EMF metrics, traces via Lambda runtime"| obs
  obs -->|"alarm state via CloudWatch alarm action"| sns
  budget -->|"cost alerts via Budgets notification"| sns
  rds -->|"failover, backup events via RDS event subscription"| sns
  sns -->|"alarm messages via SNS subscription"| qal
  qal -->|"alarm messages via SQS event source mapping"| worker
  browser -->|"notifications dropdown via GET /v1/admin/alerts"| apigw
  trail -->|"API audit events via CloudTrail delivery"| obs
  gha -->|"zip artifact via S3 PutObject (OIDC role)"| s3a
  gha -->|"upgrade head via Lambda Invoke"| migrate
  s3a -->|"code package via Lambda UpdateFunctionCode"| api
```

## 3. How services communicate

Browsers call API Gateway with a Cognito access token. `api` calls Stripe inline only for Checkout, SetupIntent, customer and portal calls. Everything else is asynchronous: committed rows (outbox, `stripe_event`, `notification`) are sent to SQS by id and consumed by `worker`; a 5-minute sweeper repairs lost sends, and the Scheduler drives `jobs`. All paths, retries and DLQs: [01 §6 communication table](01-architecture.md#6-communication-table).

## 4. Database

One PostgreSQL 18 schema of 60 tables, with a foreign key for every relationship. There is no `school_id`: one school (08 P2-7). Composite FKs bind each billing row to its account's customer, product and parent rows, and enrolment rows to the same program, student and parent. Money is stored in minor units, statuses are enums (transitions in 05 §6a), and legacy data arrives through a gated ETL (05 §9). Design: [05-data-model.md](05-data-model.md). **To view the ERD:** copy all of [05-data-model.dbml](05-data-model.dbml) and paste it into <https://dbdiagram.io/d>.

## 5. API

REST + JSON at `https://api.<domain>/v1`. Paths use plural kebab-case nouns, and actions are `POST /{id}/{verb}`; staff routes sit under `/school/…` (one school, 08 P2-7) and org administration under `/admin/…`. Every POST needs an `Idempotency-Key`, and Stripe writes return 202. Errors use RFC 9457 and lists use cursors. 11 routes are public (02 §2); every other route needs a Postgres permission (deny by default). Specification and the mapping of all 179 legacy methods: [02-api.md](02-api.md).

## 6. Stripe

- **Organization keys, no Connect.** The app holds two restricted org keys per environment and nothing per account; the internet-facing `api` key cannot move money.
- **The server sets `Stripe-Context`.** One adapter adds the context and the pinned version to every call, for active registry rows only. No request ever names an account. Non-app accounts in the org are on an ignore list: no calls, no alarms (08 P2-5).
- **The database keeps accounts apart.** Each Stripe row stores its account, composite FKs stop links to another account's customer or product, and events match rows by `(account, object id)`.
- **Commit first, then call Stripe.** The worker sends `Idempotency-Key = sbl:{env}:{op}:{row}:{gen}` with frozen parameters, so a retry cannot charge twice.
- **Events converge.** Each event is verified, deduplicated, answered 200 and queued; the worker re-fetches the object and applies only forward transitions, and daily reconciliation fills gaps.

Failure handling: [03 §13 failure matrix](03-stripe.md#13-failure-matrix) (39 scenarios).

## 7. Notifications and metrics

All 22 app emails are `notification` rows (customer emails in English and Arabic, 08 P2-37; all transactional, 08 P2-36), written in the business transaction with a dedupe key and sent via SQS → `worker` → SES. Bounces feed a suppression list. Observability: redacted JSON logs, Lambda tracing, 46 EMF series, an `audit_event` table plus CloudTrail, and 40 alarms routed to `ops-critical` or `ops-warning`. Every admin sees all alarms in the portal's notifications dropdown, and Sev1 alarms also email a shared admin address (08 P2-12). SLOs: 99.5 % availability, p99 under 1 s (under 3 s for the 11 routes that wait on Stripe, 08 P2-15, P2-44). Details: [04-notifications-observability.md](04-notifications-observability.md).

## 8. Tech stack

| Area | Choice | Reason |
|---|---|---|
| Backend | Python 3.14, FastAPI (sync), Mangum on Lambda | One ASGI app everywhere |
| ORM | SQLAlchemy 2 + psycopg 3, Alembic | Typed models; `alembic check` gate |
| Validation | Pydantic v2, pydantic-settings | Contract and generated OpenAPI |
| Testing | pytest, Testcontainers PG 18, moto, Stripe sandboxes, Hypothesis, Schemathesis, k6 | Real DB and Stripe behaviour |
| IaC | Terraform `~> 1.14`, local modules, `terraform test`, tflint, checkov | Terraform-only; drift checked nightly |
| CI/CD | GitHub Actions + OIDC; staging → approval → prod; alias rollback | No stored keys; one artifact |
| Docker | Compose for dev (Postgres, Stripe CLI); build image only | No registry (ADR-03) |
| Observability | Powertools Logger + Metrics, X-Ray, CloudWatch, CloudTrail | Native, cheap at 0.1 RPS |

## 9. Monthly cost

| USD/month, list prices | 1× (measured) | 3× | 10× |
|---|---:|---:|---:|
| **Prod** (incl. Amplify) | **133.21** | 160.74 | 300.94 |
| Prod + staging (net of the $2,000/yr credit) | 169.16 (2.49) | 196.69 (30.02) | 336.89 (170.22) |

The as-is bill is $161.59, and the ceiling is $160. The owner accepts the overrun (08 P2-11), now $9 at us-east-1 list prices (08 P2-23); the savings stay available if the credits end: a NAT instance (−$29) and an RDS reserved instance (−$14). Details: [08-cost.md](08-cost.md).

## 10. Testing

Expected results are generated from the specs (permission table, state diagrams, DBML, failure matrix), and tests always use real Postgres. Stripe is tested at three levels: a fault-injecting transport, a CI sandbox organization, and staging with the real destination. Every test also checks the `Stripe-Context` and account isolation. Gates: 92 % coverage, mutation testing on payments, and a prod load test. Details: [07-testing.md](07-testing.md).

## 11. Traceability

| Phase 1 issue (Critical/High) | Resolved in | How |
|---|---|---|
| API-1, ARC-1, DM-1, STR-1 | ADR-06, 14 | No secret stored; legacy keys rolled |
| API-2, ARC-2, API-4, API-5, API-7 | ADR-08; 02 §2 | Postgres RBAC, deny by default |
| API-3, API-9, DM-9, STR-12 | 02 C-4; 03 E-5 | Identity from the token; ownership → 404 |
| API-10, DM-5, DM-6, STR-2 – 4, STR-7, ARC-7, MON-2, MON-3 | ADR-13 | Thin events, handler per type, alarm |
| DM-2, DM-3, DM-11, STR-6, STR-8 – 10, API-11 | ADR-11 | Outbox first, keys, event dedup |
| API-6, API-8, STR-11; STR-5 | 03 §1, §2 | Server-side prices; pinned version |
| ARC-3, DM-26; ARC-4, REQ-1 | 01 A-6, A-9 | IAM DB auth; quota 1,000, 56-connection cap |
| ARC-5, DM-28; COS-2 | ADR-05, 01 | PITR, backups; no endpoints |
| ARC-6, ARC-8, MON-1, MON-4 | 01, 04 | DLQs, alarms; no WAF (accepted) |
| DM-4, DM-7, DM-8, DM-10 | 05 §6 | `sub` identity, sequence, no sentinels, row lock |
| COS-1 | 08 CR-1 | **Accepted by the owner (08 P2-11):** budgets per environment (tag-filtered) |

| FR/NFR | Covered by design | Tests |
|---|---|---|
| FR-1, FR-14 | Cognito, JIT user (01 A-4, A-5) | T-FR-01, 02, 22 |
| FR-2, FR-3 | 02 §3.6; 03 U-5, U-7, U-8 | T-FR-03, 04, 06; T-STR-01 – 07 |
| FR-4, FR-5, FR-12 | 02 §3.3 – §3.5; 05 §6a | T-FR-05, 07 – 10; T-CON-01, 04 |
| FR-6, FR-7, FR-9 | 02 §3.7; 03 U-1 – U-4 | T-FR-11 – 18 |
| FR-8, FR-16 | ADR-13; 01 §4 | T-FR-24, 25; T-STR-12 – 15; T-REC |
| FR-10, FR-11, FR-13, FR-15 | Discounts; RBAC; recipient lists; registry | T-FR-19 – 21, 23; T-AUZ |
| NFR-1 – 10, 13, 14, 16, 26 | SnapStart, reserved concurrency, Multi-AZ, PITR | T-LOAD-01 – 07; T-NFR-02 – 05 |
| NFR-11, 12, 19, 23 | Outbox, keys, alarms | T-OBX; T-API-04; T-FR-27; T-NFR-12 |
| NFR-15, 17, 18, 25, 29 | ETL once; domain; no secret column; budgets | T-NFR-08, 09, 11 |
| NFR-20 – 22, 24, 27, 28, 30 | Stripe iframes; redaction; us-east-1 only (08 P2-23); audit; ADR-06/07 | T-NFR-06, 07, 10; T-TEN; T-PERM |

## 12. Build order

| Phase | Delivers | Exit gate |
|---|---|---|
| 0 Prerequisites | Lambda quota 10 → 1,000 in the existing account (00 R-4); cost-allocation tags activated by the payer admin; sandboxes (OQ-5 and OQ-8 decided, 08 P2-1, P2-4) | Quota, tags and sandboxes ready |
| 1 Foundation | Repo scaffold (new repo, CR-3; no legacy files to remove), CI, dev account bootstrap, Terraform bootstrap, network, KMS, secrets, SNS, budgets | Clean `plan` |
| 2 Data | RDS, Alembic baseline, roles and grants, ETL dry run | T-MIG-01 – 05 |
| 3 API | HTTP API, Cognito, RBAC, non-payment routes, idempotency | T-AUZ, T-TEN, T-API |
| 4 Payments | Adapter, registry, outbox, destination, money flows, reconciliation | T-STR, T-PERM; ops runbooks, the Security doc and the Migration doc written and approved (08 P2-50) |
| 5 Notifications | SES, templates in English and Arabic (08 P2-37), alarms, dashboards, runbooks | T-NFR-12, T-FR-26; Arabic text checked by the staff reviewer named by the owner (08 P2-39) |
| 6 Cutover | Portal; website team's GiveWP connection check before rehearsal 1 (00 OQ-8, 08 P2-4); 2 rehearsals; load test; DNS records added by hand at the DNS provider (08 P2-19); verified legacy backup → freeze (at most one day, 08 P2-19) → ETL → destination → Amplify `main` to the new API (08 P2-25) → replay | Discount replay differences all explained (07 T-MIG-10, 08 P2-49); backup restore-tested before the freeze; fix-forward only after the point of no return (08 P2-8) |

## 13. Risks and open questions

| Risk | Mitigation |
|---|---|
| New Stripe org features; shared key and destination (R-6, R-7, R-9) | Staging proof; restricted keys; fallback |
| Cost (R-2), p99 (R-1), portal (R-3), GiveWP keys (R-8) | 08 §4; load test; gates; website team's GiveWP check before rehearsal 1 (OQ-8, 08 P2-4) |
| Legacy keys and DB password exposed until cutover (R-11, accepted by the owner, 08 P2-3) | Roll everything at cutover; review request logs before cutover |
| One NAT: losing its AZ stops payments, emails and queue work (01 AR-1, accepted by the owner, 08 P2-13) | Manual `nat_az` switch, ≤ 30 min after notice; alarms reach admins without the NAT; nothing is lost, only delayed |
| Shared account: staging, prod, the legacy stack and Horilla (00 R-13, ARC-12 accepted by the owner, 08 P2-25) | `sabeel-<env>-` names, per-env IAM boundaries (07 T-TF-07), key and resource policies naming only the env's roles; legacy stack off after cutover |
| A stolen Stripe org key works from anywhere if org keys take no IP policy (00 R-14, accepted by the owner, 08 P2-51) | Minimum-permission keys, Stripe-call alarms, weekly review of Stripe API activity by an admin |

| Open question | Source |
|---|---|
| Are organization API keys and `Stripe-Context` acceptable under the no-Connect policy? **Resolved 2026-12-04: yes** (08 P2-1) | 00 OQ-5 |
| Access policies on org keys. School count: resolved 2026-12-05, one school (08 P2-7). GiveWP keys: decided 2026-12-05, the website team checks before rehearsal 1 (08 P2-4). Non-app accounts: resolved 2026-12-05, kept in the org on an ignore list (08 P2-5) | 00 OQ-6 – OQ-10 |
| Membership channel (C-1): resolved 2026-12-04, app only (08 P2-2). Cost ceiling: accepted 2026-12-05 (08 P2-11). Credits: resolved 2026-12-05, shared across the Organization and renewed yearly (08 P2-24) | 00 OQ-1, OQ-3; 08 OQ 1–2 |
| Time zone: resolved 2026-12-05, `America/Halifax` (08 P2-20); alarm recipients: resolved 2026-12-05, the portal dropdown for every admin plus Sev1 email (08 P2-12); DNS: resolved 2026-12-05, records added by hand at the current provider (08 P2-19); region: resolved 2026-12-05, us-east-1 only with no second region, and Amplify stays in the existing account (08 P2-23, P2-25); AWS accounts: resolved 2026-12-05, staging and prod are two deployments in the existing account (08 P2-25); no region SCP (08 P2-26); guest donations: resolved 2026-12-05, one-time only (08 P2-14) | 01 OQ-A1 – A3; 02 OQ-1 |

Work for docs that do not exist yet (Security, Migration, ops runbooks, front end) is in the hand-off register, [10-review-log.md](10-review-log.md) §3.

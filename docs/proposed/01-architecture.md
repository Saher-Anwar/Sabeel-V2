# 01 – Architecture (target system)

Binding input: [00-decisions.md](00-decisions.md) (ADR-01 … ADR-14). Requirements: [07-requirements.md](../current/07-requirements.md), owner answers: [08-answers.md](../current/08-answers.md). Phase 1 issue IDs (ARC, MON, COS, REQ, STR, DM, API) refer to `docs/current/`. Everything here is **[PROPOSED]** unless it quotes a Phase 1 fact. One environment is drawn (prod); staging has the same shape with the differences in §3 and §10 (ADR-09); both are deployments in the existing (legacy) AWS account (08 P2-25). Region us-east-1 (08 P2-23). Prices are from 00 unless marked "≈" (estimates sent to the cost doc, see Requests).

## 0. Decisions (this doc)

These refine the ADRs. They do not change them, except A-7 and A-13, which are filed under "Requests to other docs".

| # | Decision [PROPOSED] | Rationale (1 line) | Traces to |
|---|---|---|---|
| A-1 | Five work queues, each with a DLQ of the same type (00 "Canonical names"): FIFO `stripe-events.fifo` (event ids) and `outbox.fifo` (Stripe writes and domain effects such as placement and account verification), standard `notifications` (emails), `ses-events` (bounces, complaints) and `ops-alerts` (alarm messages for the portal's notifications dropdown, 04 O-9, 08 P2-12). All are consumed by `worker`. Messages carry only row IDs, except the two SNS-fed queues (SES event JSON, alarm JSON) | One DLQ and alarm per failure domain; per-object order for money (03 D-6); no PII or money data in queues | ADR-04, ADR-11, NFR-21, ARC-6 |
| A-2 | The producer enqueues the row ID after COMMIT. The `outbox-sweeper` job (every 5 min) re-enqueues `pending` outbox, `received` stripe_event and `queued` notification rows older than 2 min | Rows are durable even if `SendMessage` fails, and no Lambda-to-Lambda calls are needed | ADR-11, ARC-10, STR-8 |
| A-3 | `POST /v1/stripe/events` is an `api` route with no JWT authorizer and its own throttle. It verifies, records, enqueues and returns 200. The re-fetch happens in `worker` | Fast 200 keeps the org destination healthy | ADR-13, STR-3, STR-7 |
| A-4 | The `app_user` row is created on the first authenticated API call, keyed by Cognito `sub`, with the verified `email` claim that a Pre Token Generation trigger adds to the access token (CR-7 §2.1). No Cognito trigger writes Postgres, and the PostAuthentication trigger is dropped | `auth-triggers` sit outside the VPC; one identity key | ADR-08, ARC-9, ARC-13, DM-4 |
| A-5 | PreSignUp checks phone uniqueness with one `ListUsers` call using `Filter: phone_number = "<e164>"` and `Limit: 1` | No DB access is needed, and the cost no longer grows with pool size | FR-14, ARC-15 |
| A-6 | Four Postgres login roles (`app_api`, `app_worker`, `app_jobs`, `app_migrator`), all IAM-authenticated. The master password is RDS-managed in Secrets Manager and used only by `migrate`, to create the roles, and for break-glass (CR-6 §2.1) | No DB password in env vars, state or git | ADR-05, ARC-3, DM-26 |
| A-7 | A separate `migrate` Lambda (same artifact, Alembic entry point) runs as `app_migrator`, invoked only by CI | DDL rights stay out of every runtime role | ADR-01 (accepted in 00 CR-2), ADR-09 |
| A-8 | 2 AZs and 3 subnet tiers (public, private, isolated). One NAT (Gateway in prod, t4g.nano instance in staging). Free S3 gateway endpoint. No interface endpoints | ADR-01 egress model at the lowest fixed cost | ADR-01, COS-2, ARC-16, ARC-21 |
| A-9 | Reserved concurrency: `api` 40, `worker` 12 (five ESMs, §4), `jobs` 3, `migrate` 1. SQLAlchemy pool size 1 with no overflow, so at most 56 DB connections (budget ≈ 60) | DB connection ceiling enforced without RDS Proxy | ADR-01, ADR-05, ARC-4, REQ-1 |
| A-10 | One customer-managed KMS key per environment (`alias/sabeel-<env>-data`, single-Region, annual rotation) for RDS, the `private` and `audit` buckets and SNS. AWS-managed keys everywhere else | Key policy limits who can decrypt minors' PII | NFR-21, ARC-5 |
| A-11 | No WAF at launch. HTTP APIs cannot attach WAF ("AWS WAF currently supports only API Gateway REST APIs", AWS re:Post, read 2026-11-14). Stage and route throttles plus access logs instead | WAF would require REST API or CloudFront, against ADR-01 | ARC-8, Q-18 (accepted, trigger in Risks) |
| A-12 | One multi-Region CloudTrail trail for the account (none exists today [CONFIRMED 2026-12-05, `cloudtrail DescribeTrails` = 0]) with log-file validation and S3 data events on both `private` buckets | Audit of every secret read and every aid-document access | NFR-24, ARC-8 |
| A-13 | (Removed 2026-12-05, 08 P2-23: no second region. RDS automated backups stay in us-east-1 with 14-day PITR; see §9 and AR-5.) | — | NFR-13, NFR-26 |
| A-14 | SES account-level suppression list (bounces, complaints) plus configuration set `sabeel`, which publishes bounce, complaint and reject events to SNS `ses-events` → SQS `ses-events` → `worker` (04 N-7, replaces "no consumer") | Keeps `notification` status and `email_suppression` true (MON-5) | MON-5, NFR-11 |
| A-15 | `public-media` is readable anonymously only under `media/*`. Uploads go to `uploads/` (presigned PUT, deleted after 1 day) and `api` copies them to `media/` after validation. No CloudFront | Separates public objects from PII and removes orphan uploads | ARC-14, API-12 |
| A-16 | Lambda versions with a `live` alias. CI publishes a version, runs `migrate`, smoke-tests, then moves the alias. Rollback = move the alias back. CI then deletes every version older than the previous one, because SnapStart caches each retained version (08 §1) | SnapStart needs published versions anyway; rollback in seconds | ADR-01, ADR-09, ADR-12 |
| A-17 | Powertools JSON logs (no `log_event`, redaction), EMF metrics and X-Ray active tracing on `api`, `worker` and `jobs` (04 O-3). Retention: Lambda 30 d prod / 14 d staging, API access logs 90 d, VPC flow logs (REJECT only) 30 d, CloudTrail copy in CloudWatch Logs 30 d (04 §2.5) | Gives an incident trail, bounds PII retention | MON-1, MON-6, MON-7, MON-8, NFR-21 |

## 1. Context diagram

```mermaid
flowchart LR
  parent["Parent / guardian"]
  donor["Donor / member"]
  staff["Teacher, school admin, org admin"]
  stripeadmin["Stripe org admin (person)"]
  ops["Operator / owner"]

  portal["Portal: Next.js on AWS Amplify (separate repo)"]
  sys["Sabeel platform (this system): prod deployment in the existing AWS account, us-east-1"]

  subgraph STRIPE["Stripe organization owned by Sabeel (no Connect)"]
    sdon["Account: donations"]
    smem["Account: membership (programs)"]
    ssch["Account: school (schools)"]
    sdest["Org event destination (thin, @organization_members)"]
  end

  wp["WordPress GiveWP (out of scope); membership form retired at cutover"]
  email["Email recipients: parents, donors, staff"]
  alarmrcpt["Shared admin mailbox: Sev1 alarm email (08 P2-12)"]
  cft["Cloudflare Turnstile: guest bot check (08 P2-14)"]
  gh["GitHub: repo + Actions CI"]
  legacy["Legacy system in the same account: stack + Cognito pool (cutover only)"]

  parent -->|"pages via HTTPS"| portal
  donor -->|"pages via HTTPS"| portal
  staff -->|"pages via HTTPS"| portal
  portal -->|"credentials, MFA code via Cognito API"| sys
  portal -->|"JSON + access token via HTTPS REST"| sys
  parent -->|"card data via Stripe Checkout / Elements"| STRIPE
  donor -->|"card data via Stripe Checkout / Elements"| STRIPE
  sys -->|"sessions, charges, subscriptions via Stripe API, org key + Stripe-Context"| STRIPE
  sdest -->|"thin event notifications via signed HTTPS POST"| sys
  stripeadmin -->|"add account, roll org keys via Stripe Dashboard"| STRIPE
  staff -->|"register account ID via portal (FR-15)"| portal
  wp -->|"donations, memberships via its own Stripe keys"| sdon
  wp -->|"memberships via its own Stripe keys"| smem
  sys -->|"receipts, notices via SES SMTP"| email
  sys -->|"Sev1 alarms via SNS email; all alarms in the portal dropdown"| alarmrcpt
  donor -->|"guest bot challenge via Turnstile widget"| cft
  sys -->|"guest token check via HTTPS siteverify"| cft
  alarmrcpt --- ops
  gh -->|"plan, apply, artifact via GitHub OIDC + AWS APIs"| sys
  sys -.->|"legacy password check via STS + Cognito API (cutover only)"| legacy
```

Notes: the system makes no `Stripe-Account` calls and creates no connected accounts (NFR-28). GiveWP keeps its own credentials; the website team checks them before the first cutover rehearsal (00 OQ-8, 08 P2-4). The WordPress membership form is retired at cutover (08 P2-2).

## 2. Container diagram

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

A simplified draw.io version with AWS icons is in [img/01-container.drawio](img/01-container.drawio) (see §12). This Mermaid diagram is the authoritative one.

## 3. Network diagram

```mermaid
flowchart TB
  inet(("Internet: Stripe API, AWS regional endpoints"))
  subgraph OUT["Outside the VPC (regional managed services)"]
    o1["API Gateway HTTP API"]
    o2["Cognito + Lambda auth-triggers"]
    o3["SQS, EventBridge Scheduler, SNS, SES"]
    o4["Secrets Manager, KMS, CloudWatch, X-Ray, CloudTrail"]
    o5["S3 buckets"]
  end
  subgraph VPC["Account VPC 10.40.0.0/16 (CR-5); prod block 10.40.16.0/20 shown, staging and dev alike; DNS hostnames on, flow logs REJECT"]
    igw["Internet Gateway"]
    s3gw["S3 gateway endpoint (route-table entry, free)"]
    subgraph AZA["AZ us-east-1a"]
      pubA["public 10.40.0.0/26 (shared): NAT Gateway + EIP (dev account: NAT instance t4g.nano, sg-nat)"]
      prvA["private 10.40.18.0/24: Lambda ENIs (sg-api, sg-worker, sg-jobs, sg-migrate)"]
      isoA["isolated 10.40.20.0/26: RDS primary (sg-db)"]
    end
    subgraph AZB["AZ us-east-1b"]
      pubB["public 10.40.0.64/26 (shared): no NAT (cost, A-8)"]
      prvB["private 10.40.19.0/24: Lambda ENIs"]
      isoB["isolated 10.40.20.64/26: RDS standby"]
    end
  end

  prvA -->|"0.0.0.0/0 via route to NAT"| pubA
  prvB -->|"0.0.0.0/0 via route to NAT (cross-AZ)"| pubA
  pubA -->|"egress via IGW"| igw
  igw -->|"HTTPS 443"| inet
  inet --- OUT
  prvA -->|"S3 prefix list via gateway endpoint"| s3gw
  prvB -->|"S3 prefix list via gateway endpoint"| s3gw
  s3gw --- o5
  prvA -->|"TCP 5432 sg-app to sg-db"| isoA
  prvB -->|"TCP 5432 sg-app to sg-db"| isoA
  isoA -.->|"synchronous replication via Multi-AZ"| isoB
  o1 -.->|"Lambda invoke via Lambda service (no VPC ingress)"| prvA
```

| Element | Rule [PROPOSED] | Why |
|---|---|---|
| Route tables | public → IGW. private (both AZs) → NAT in AZ a + S3 gateway endpoint. isolated → `local` only | RDS has no route out (NFR-21) |
| `sg-api`, `sg-worker`, `sg-jobs`, `sg-migrate` | No ingress. Egress TCP 443 to `0.0.0.0/0` and TCP 5432 to `sg-db` only | Per-function SGs make flow logs attributable |
| `sg-db` | Ingress TCP 5432 from the four app SGs. No egress rules | Only app Lambdas reach Postgres |
| `sg-nat` (dev account, CR-5) | Ingress all from the private subnet CIDRs. Egress `0.0.0.0/0` | NAT instance |
| NACLs | Default on public and private. Isolated NACL allows only the VPC CIDR | Second layer around RDS |
| Outside the VPC | API Gateway, Cognito, `auth-triggers`, SQS, Scheduler, SNS, SES, Secrets Manager, KMS, CloudWatch, CloudTrail, S3, Amplify | Managed regional services; VPC Lambdas reach them through NAT (S3 through the gateway endpoint) |
| Not used | Interface endpoints (ADR-01, COS-2), RDS Proxy (ADR-05), second NAT (A-8, risk AR-1, accepted by the owner, 08 P2-13) | Cost |
| CIDRs | **CR-5:** one VPC per account, 10.40.0.0/16, built by the bootstrap: public tier 10.40.0.0/20 (shared), prod 10.40.16.0/20, staging 10.40.32.0/20, dev 10.40.48.0/20, the subnets above at the same offsets in each block; each isolated NACL allows only its own block; one NAT per account (gateway in the legacy account). Before CR-5: 10.40/20 prod, 10.41/20 staging. No overlap with the account's other VPCs: two legacy 10.30.0.0/16 and the default 172.31.0.0/16 [CONFIRMED 2026-12-05, `ec2 DescribeVpcs`] | Allows peering for the ETL if the migration doc needs it |

## 4. Async and event flow

```mermaid
flowchart LR
  sdest["Stripe org destination"]
  api["Lambda api"]
  jobs["Lambda jobs"]
  worker["Lambda worker"]
  sched["EventBridge Scheduler (America/Halifax)"]
  qev["SQS stripe-events.fifo"]
  qob["SQS outbox.fifo"]
  qnt["SQS notifications"]
  qse["SQS ses-events"]
  qal["SQS ops-alerts"]
  dev["DLQ stripe-events (FIFO)"]
  dob["DLQ outbox (FIFO)"]
  dnt["DLQ notifications"]
  dse["DLQ ses-events"]
  dal["DLQ ops-alerts"]
  dsc["scheduler-dlq"]
  mail["Shared admin mailbox"]
  alarm["CloudWatch alarms"]
  sns["SNS ops-critical, ops-warning"]
  stripe["Stripe API"]
  ses["SES"]
  snse["SNS ses-events"]
  notused["Not provisioned: EventBridge bus, Step Functions (ADR-04)"]

  sdest -->|"thin event via HTTPS POST, Stripe retries up to 3 days"| api
  api -->|"event id via SendMessage after stripe_event insert"| qev
  api -->|"outbox id via SendMessage after COMMIT"| qob
  api -->|"notification id via SendMessage after COMMIT"| qnt
  sched -->|"job + scheduled time via Lambda invoke, retry 3, max age 1 h"| jobs
  sched -.->|"undelivered invoke via Scheduler DLQ"| dsc
  jobs -->|"unsent and due outbox ids via SendMessage"| qob
  jobs -->|"unsent and gap-filled event ids via SendMessage"| qev
  jobs -->|"unsent notification ids via SendMessage"| qnt
  qev -->|"batch 5 via FIFO ESM, max concurrency 3"| worker
  qob -->|"batch 5 via FIFO ESM, max concurrency 3"| worker
  qnt -->|"batch 5 via ESM, max concurrency 2"| worker
  qse -->|"batch 5 via ESM, max concurrency 2"| worker
  qal -->|"batch 5 via ESM, max concurrency 2"| worker
  worker -->|"follow-up outbox id via SendMessage"| qob
  worker -->|"notification id via SendMessage"| qnt
  worker -->|"writes with Idempotency-Key via HTTPS"| stripe
  worker -->|"email via SESv2 SendEmail"| ses
  ses -->|"bounce, complaint, reject via event destination"| snse
  snse -->|"SES event via SNS subscription"| qse
  qev -.->|"after 5 receives via redrive policy"| dev
  qob -.->|"after 5 receives via redrive policy"| dob
  qnt -.->|"after 5 receives via redrive policy"| dnt
  qse -.->|"after 5 receives via redrive policy"| dse
  qal -.->|"after 5 receives via redrive policy"| dal
  dev -->|"visible messages > 0 via metric alarm"| alarm
  dob -->|"visible messages > 0 via metric alarm"| alarm
  dnt -->|"visible messages > 0 via metric alarm"| alarm
  dse -->|"visible messages > 0 via metric alarm"| alarm
  dal -->|"visible messages > 0 via metric alarm (Sev1)"| alarm
  dsc -->|"visible messages > 0 via metric alarm"| alarm
  alarm -->|"Sev1 or Sev2 via SNS publish, ALARM and OK"| sns
  sns -->|"both topics via SNS subscription"| qal
  sns -->|"ops-critical only via SNS email subscription"| mail
```

| Path | Retry policy [PROPOSED] | Terminal failure | Idempotency |
|---|---|---|---|
| Stripe → `POST /v1/stripe/events` | Stripe retries non-2xx for up to 3 days. The handler returns 200 after verification, including for rejected events (ADR-13) | Signature failure → 400 + alarm. Gaps → daily backfill from Stripe events list (30-day window) | `stripe_event` PK |
| `stripe-events.fifo`, `outbox.fifo`, `notifications`, `ses-events`, `ops-alerts` → `worker` | ESM batch 5, `ReportBatchItemFailures` (FIFO queues use the Powertools FIFO processor with `skip_group_on_error`, 06 §3), visibility 360 s (6 × 60 s timeout), `maxReceiveCount` 5, retention 4 d, DLQ of the same type, DLQ retention 14 d, SSE-SQS | DLQ → alarm → manual redrive (`StartMessageMoveTask`) after the fix | Event PK, outbox deterministic key → Stripe `Idempotency-Key` (after 24 h the stored Stripe ID is checked first, ADR-11), notification `dedupe_key` |
| Long retries (03 §8) | A retry due later than the visibility window (F-07 after 1 h, F-09 up to 23 h, F-11 up to 1 h) sets `next_attempt_at`, acknowledges the message and is re-enqueued by `outbox-sweeper` when due | Outbox row `dead` after 8 attempts → `outbox-dead` alarm (04 §2.4) | Same key and frozen request |
| Scheduler → `jobs` | `MaximumRetryAttempts` 3, `MaximumEventAgeInSeconds` 3600, flexible window off | `scheduler-dlq` → alarm; the job can be re-run by hand for the same date | `job_run (job, run_date)` unique (ADR-11) |
| `api` → SQS after commit | SDK retries (standard mode, 3) | Row stays unsent → sweeper | The row is the source of truth |
| Concurrency | ESM max concurrency 3 + 3 + 2 + 2 + 2 = 12 = `worker` reserved concurrency (A-9); 2 is the SQS ESM minimum | Throttled messages stay in SQS | — |

Scheduled jobs (`jobs` Lambda, one schedule each, `America/Halifax` (08 P2-20); names are canonical in 00):

| Schedule | Time | Work | Requirement |
|---|---|---|---|
| `outbox-sweeper` | every 5 min | Re-enqueue `pending` outbox, `received` stripe_event and `queued` notification rows older than 2 min; emit `OutboxPending`, `OutboxOldestAgeSeconds`, `OutboxDead` | A-2, ADR-11 |
| `synthetic-check` | every 5 min | `GET https://api.<domain>/v1/health`, emit `SyntheticOk` | 04 O-6, NFR-26 |
| `destination-health` | every 15 min | Read the org event destination and emit a status metric | ADR-13, MON-3 |
| `reconciliation` | daily 03:30 | Compare mirrors with Stripe per active account, enqueue missed events (03 §9) | ADR-11, STR-2, STR-4 |
| `housekeeping` | daily 04:30 | Retention purges and the 7-year student anonymisation, aid-document and homework deletion (05 §7, 08 P2-9), poll open/close (replaces the legacy PollScheduler), flag saved cards that expire within 90 days (03 F-04) | 05 §7, BTL, STR-17 |
| `scheduled-donations` | daily 06:00 | Due donation schedule items → outbox rows | FR-6, STR-10 |
| `tuition-scanner` | daily 07:00 | Due `scheduled` subscriptions and term-end cancellations → outbox rows | FR-5, STR-9 |

## 5. Key flow sequences

Payment details (Checkout, intents, dunning, refunds) are in 03-stripe.md. These diagrams show only the architecture path.

### 5.1 Sign-up, sign-in and an authorized request (FR-1, FR-11, FR-12, FR-14)

```mermaid
sequenceDiagram
  autonumber
  participant B as Browser (portal)
  participant CG as Cognito
  participant T as auth-triggers
  participant GW as API Gateway
  participant A as api Lambda
  participant DB as RDS
  B->>CG: SignUp (email, password, phone)
  CG->>T: PreSignUp (phone from the phone_number attribute, 00 OQ-4)
  T->>CG: ListUsers filter phone_number equals value, limit 1
  alt phone already used
    T-->>CG: raise error
    CG-->>B: sign-up rejected
  else unique
    CG-->>B: verification email (SES)
  end
  B->>CG: InitiateAuth USER_SRP_AUTH (staff also answer TOTP challenge)
  CG-->>B: access, ID and refresh tokens
  B->>GW: GET /v1/... with Bearer access token
  GW->>GW: JWT authorizer checks signature (cached JWKS), exp, iss, client_id
  alt invalid token
    GW-->>B: 401
  else valid
    GW->>A: invoke alias live with claims.sub
    A->>DB: BEGIN, upsert app_user by sub and email claim (first call only, CR-7), load permissions and scopes
    alt not permitted
      A-->>B: 403
    else permitted
      A->>DB: query, COMMIT
      A-->>B: 200 JSON
    end
  end
```

### 5.2 Donation checkout and fulfilment (FR-6, FR-16, Key Flow 1)

```mermaid
sequenceDiagram
  autonumber
  participant B as Browser
  participant A as api Lambda
  participant DB as RDS
  participant S as Stripe (donations account)
  participant Q as SQS stripe-events.fifo
  participant W as worker Lambda
  participant N as SQS notifications
  participant M as SES
  B->>A: POST /v1/checkout-sessions (product_id, amount_cents) + Idempotency-Key
  A->>DB: resolve product to registry ref (purpose donations, active), insert pending payment_attempt, COMMIT
  A->>S: create Checkout Session (api key, Stripe-Context, Idempotency-Key)
  S-->>A: session id + client_secret
  A->>DB: attempt open, store session id
  A-->>B: attempt id + client_secret + publishable_key
  B->>S: embedded Checkout (card data goes to Stripe only)
  S->>A: POST /v1/stripe/events thin notification (context = account)
  A->>A: verify signature, context, livemode, registry status
  A->>DB: INSERT stripe_event ON CONFLICT DO NOTHING
  A->>Q: SendMessage event id (group = account + object)
  A-->>S: 200
  Q->>W: event id
  W->>S: retrieve the related object (worker key, same context)
  W->>DB: status-guarded update, receipt number, notification row, COMMIT
  W->>N: SendMessage notification id
  N->>W: notification id
  W->>M: SESv2 SendEmail with the receipt PDF
```

### 5.3 Enrolment: submit, placement and approval (FR-2, FR-5, Key Flow 2)

```mermaid
sequenceDiagram
  autonumber
  participant P as Parent browser
  participant AD as School admin browser
  participant A as api Lambda
  participant DB as RDS
  participant S as Stripe (school account)
  participant O as SQS outbox.fifo
  participant N as SQS notifications
  participant W as worker Lambda
  P->>A: POST /v1/student-applications/{id}/setup-intents
  A->>S: create SetupIntent (api key, school context)
  A-->>P: client_secret + publishable_key
  P->>S: confirm card (Payment Element)
  P->>A: PUT .../payment-method, then POST .../submit
  A->>DB: status submitted, waitlist entry, outbox placement row, notification rows (parent, staff list), COMMIT
  A->>O: SendMessage outbox id
  A->>N: SendMessage notification ids
  O->>W: placement op
  W->>DB: lock classroom FOR UPDATE, enroll if seats remain, COMMIT
  N->>W: emails (FR-13 recipients from notification_recipient)
  AD->>A: POST /v1/school/student-applications/{id}/approve
  A->>DB: permission check scoped to school, status guard, outbox rows (book fee, subscription or deferral), COMMIT
  A->>O: SendMessage outbox ids
  A-->>AD: 202 + operation id
  O->>W: outbox id
  W->>S: PaymentIntent or Subscription (worker key, stored account ref, Idempotency-Key)
  W->>DB: store Stripe id, mark outbox done
  Note over S,W: resulting Stripe events return through the 5.2 event path
```

### 5.4 Scheduled charges: deferred tuition and scheduled donations (FR-5, FR-6, Key Flows 3 and 4)

```mermaid
sequenceDiagram
  autonumber
  participant SC as EventBridge Scheduler
  participant J as jobs Lambda
  participant DB as RDS
  participant O as SQS outbox.fifo
  participant W as worker Lambda
  participant S as Stripe
  SC->>J: tuition-scanner, scheduled time 07:00 America/Halifax
  J->>DB: INSERT job_run (job, date) ON CONFLICT DO NOTHING
  alt already ran for this date
    J-->>SC: exit
  else first run
    J->>DB: select due pending subscriptions, insert outbox rows with deterministic keys, COMMIT
    J->>O: SendMessage outbox ids
  end
  O->>W: outbox id
  W->>S: create Subscription or off-session PaymentIntent (Idempotency-Key)
  alt Stripe error or timeout
    W-->>O: batch item failure, message retried, then DLQ and alarm
  else success
    W->>DB: store Stripe id, delete or close pending row, COMMIT
  end
  Note over J,O: outbox-sweeper re-enqueues rows still unsent after 2 min
```

### 5.5 Register a Stripe account (FR-15: a replacement or a future app account)

```mermaid
sequenceDiagram
  autonumber
  participant SA as Stripe org admin
  participant OA as Org admin browser
  participant A as api Lambda
  participant DB as RDS
  participant O as SQS outbox.fifo
  participant W as worker Lambda
  participant S as Stripe
  SA->>S: add or create the account in the organization (Dashboard)
  OA->>A: POST /v1/admin/stripe-accounts (purpose, acct id, publishable key)
  A->>DB: permission check (stripe_account.manage), insert stripe_account pending, outbox account_verify row, COMMIT
  A->>O: SendMessage outbox id
  A-->>OA: 202 + operation id
  O->>W: account_verify op
  W->>S: GET /v1/account (worker key, Stripe-Context = acct)
  W->>DB: verified_at if id, key mode, pk prefix, CA, cad, charges_enabled pass, else reason
  OA->>A: POST /v1/admin/stripe-accounts/{id}/probe
  A->>S: create SetupIntent (api key, verification op while pending)
  A-->>OA: client_secret + registered publishable key
  OA->>S: Stripe.js retrieves the SetupIntent with the registered pk_
  OA->>A: POST /v1/admin/stripe-accounts/{id}/confirm-probe (retrieved)
  A->>S: cancel the SetupIntent
  alt account checks and probe both passed
    A->>DB: status active, pk_verified_at
  else
    A->>DB: stays pending with reason
  end
  Note over SA,S: no secret, no Terraform change, no deploy, no Stripe endpoint per account (ADR-13)
```

## 6. Communication table

| # | From | To | Data | Mechanism | Sync/Async | Retry/DLQ | Requirement |
|---|---|---|---|---|---|---|---|
| 1 | Browser | Amplify portal | Pages, JS | HTTPS | Sync | Browser | NFR-16 |
| 2 | Browser | Cognito | Credentials, TOTP | Cognito user pool API (SRP) | Sync | User retries | FR-1, ADR-08 |
| 3 | Cognito | `auth-triggers` | Sign-up attributes | PreSignUp trigger (5 s limit) | Sync | None; sign-up fails | FR-14 |
| 4 | `auth-triggers` | Cognito | Phone filter | `ListUsers` SDK | Sync | SDK retry (3) | FR-14, ARC-15 |
| 5 | Cognito | `auth-triggers` → legacy pool | Legacy username, password | UserMigration trigger, same-account `AdminInitiateAuth` through a migration-only app client on the legacy pool (cutover only; 08 P2-25, OQ-A7) | Sync | None | ADR-12 |
| 6 | Browser | API Gateway | JSON + access token | HTTPS, TLS 1.2+ | Sync | Client, with `Idempotency-Key` on writes | FR-1 – FR-15 |
| 7 | API Gateway | Cognito | JWKS | JWT authorizer fetch, cached | Sync | API Gateway | ADR-08 |
| 8 | API Gateway | `api` | HTTP API v2 event + claims | Lambda proxy invoke on alias `live` | Sync (≤ 30 s) | None | ADR-01 |
| 9 | `api` / `worker` / `jobs` / `migrate` | RDS | SQL | psycopg 3, `sslmode=verify-full`, IAM auth token | Sync | One retry on serialization failure | NFR-12 |
| 10 | `api`, `worker`, `jobs` | Secrets Manager | Org keys, signing secret | `GetSecretValue` through NAT, 5-min cache | Sync | SDK retry | ADR-14 |
| 11 | `api` | Stripe | Checkout Session, SetupIntent, Customer | HTTPS through NAT, `Stripe-Context`, `Stripe-Version`, `Idempotency-Key` | Sync | SDK retries (2) with the same key | FR-2, FR-3, FR-6, ADR-06 |
| 12 | `api` | SQS `outbox.fifo`, `notifications` | Row IDs | `SendMessage` after COMMIT | Async | Sweeper (#21) | ADR-11 |
| 13 | Stripe org destination | API Gateway → `api` | Thin event notification | Signed HTTPS POST `/v1/stripe/events` | Async | Stripe up to 3 days; always 200 after verification | FR-16, ADR-13 |
| 14 | `api` | SQS `stripe-events.fifo` | Event ID (group = account + object) | `SendMessage` after `stripe_event` insert | Async | Sweeper (#21), daily gap-fill | ADR-13 |
| 15 | SQS (5 queues) | `worker` | IDs; SES event JSON on `ses-events`; alarm JSON on `ops-alerts` | Event source mapping, batch 5, partial batch failures (FIFO: per-group) | Async | 5 receives → DLQ → alarm | ADR-04 |
| 16 | `worker` | Stripe | Event and object re-fetch; PaymentIntent, Subscription, Product, Price, Coupon writes; `GET /v1/account` | HTTPS through NAT, worker key | Sync | SQS retry with the same `Idempotency-Key` | ADR-06, ADR-11, FR-15 |
| 17 | `worker` | SES | Emails, receipt PDFs | SESv2 `SendEmail` through NAT, configuration set `sabeel` | Sync | SQS retry → DLQ | FR-6, FR-13, MON-4 |
| 18 | SES | Recipients | Email | SMTP | Async | SES; suppression list | FR-6 |
| 18a | SES | SNS `ses-events` → SQS `ses-events` | Bounce, complaint, reject events | Configuration-set event destination, SNS → SQS subscription | Async | SNS delivery retries; DLQ | MON-5, 04 N-7 |
| 18b | `worker` | S3 `private` | Receipt PDFs | `PutObject` through the gateway endpoint | Sync | SQS retry | FR-6 |
| 19 | Scheduler | `jobs` | Job name, scheduled time | Scheduler Lambda target | Async | 3 retries, 1 h → Scheduler DLQ | FR-8, ARC-20 |
| 20 | `jobs` | Stripe | Events list per active context, destination status | HTTPS through NAT, worker key | Sync | Next run | ADR-13 |
| 21 | `jobs` | SQS `stripe-events.fifo`, `outbox.fifo`, `notifications` | Swept, due and backfilled IDs | `SendMessage` | Async | Next run | A-2 |
| 21a | `jobs` | API Gateway | `GET /v1/health` (synthetic check) | HTTPS through NAT to the public domain | Sync | Next run (5 min) | 04 O-6, NFR-26 |
| 22 | `api` | S3 `private` | Presigned PUT/GET (5 min) | SigV4 presign (no network call) | Sync | — | FR-2 |
| 23 | Browser | S3 `private`, `public-media` | Document and image bytes | Presigned HTTPS; anonymous GET on `media/*` | Sync | Client | FR-2, FR-4, FR-7 |
| 24 | `api` | S3 `public-media` | `uploads/` → `media/` copy | S3 SDK through the gateway endpoint | Sync | SDK retry | A-15 |
| 25 | All Lambdas | CloudWatch, X-Ray | JSON logs, EMF metrics, traces | Lambda runtime | Async | — | MON-1, MON-7 |
| 26 | CloudWatch alarms, Budgets, RDS events | SNS `ops-critical` / `ops-warning` → SQS `ops-alerts` → `worker` → `ops_alert` → portal dropdown; `ops-critical` also → shared admin email | Alarm (ALARM and OK), cost alert, RDS event | SNS → SQS subscription; SNS email | Async | SNS delivery retries; SQS DLQ → Sev1 alarm (email) | MON-1, NFR-19, NFR-25, 08 P2-12 |
| 27 | `api` | Cloudflare Turnstile siteverify | Guest bot token, client IP | HTTPS through NAT, secret from Secrets Manager | Sync | Fails closed: the guest gets 503 and retries; signed-in checkout is unaffected | FR-6, REV-09, 08 P2-14 |
| 27 | GitHub Actions | AWS | Plan, apply, zip upload, `migrate` invoke, alias update | OIDC `AssumeRoleWithWebIdentity` | Sync | Re-run job | ADR-09 |
| 29 | All AWS API calls | CloudTrail → S3 `audit` | Management events, S3 data events (`private`) | CloudTrail delivery | Async | CloudTrail | NFR-24 |

## 7. Service table

| Service | Purpose | Key config [PROPOSED] | Why (FR/NFR/issue) | Alternative rejected |
|---|---|---|---|---|
| API Gateway HTTP API | Single public entry | Custom domain `api.<domain>` (ACM, TLS 1.2), `$default` stage; routes `ANY /v1/{proxy+}` with the JWT authorizer plus the 11 public routes of 02 §2, each with its own throttle (02 C-14); integration on the `api:live` alias; stage throttle 50 rps / burst 100; access logs (90 d); CORS configured in the gateway (not the app, so preflights skip the authorizer) = portal origins only | NFR-5, NFR-17, ARC-8, ARC-11, MON-2, STR-29 | REST API: WAF possible, but slower and pricier; ADR-01 chose HTTP API |
| Lambda | All compute | python3.14 arm64, one zip for all five functions (06 B-1). `api` 1 GB / 20 s / SnapStart (prod) / RC 40. `worker` 512 MB / 60 s / RC 12. `jobs` 512 MB / 300 s / RC 3, payload `{job, scheduled_time}`. `migrate` 512 MB / 900 s / RC 1, returns the Alembic revision. `auth-triggers` 256 MB / 5 s, outside VPC, `boto3` + stdlib only. Env vars hold names only, e.g. `SABEEL_QUEUES` (queue name → URL JSON). Quota 1,000 | ADR-01, REQ-1, REQ-2, NFR-7 | Fargate (ADR-01 fallback) |
| Cognito | Identity | Pool per env, Essentials, email username, case-insensitive, TOTP MFA for staff (ADR-08; the security doc defines how it is enforced), PreSignUp, Pre Token Generation `V2_0` (adds the verified `email` to access tokens, CR-7) and UserMigration (cutover only) triggers attached by Terraform, access tokens 60 min | FR-1, FR-14, ARC-15, D-4 | Self-built auth |
| RDS PostgreSQL 18 | System of record | Prod t4g.small Multi-AZ, staging t4g.micro single-AZ, gp3 20 GB with autoscaling to 100 GB, `rds.force_ssl=1`, IAM auth, managed master secret, PITR 14 d, deletion protection, CloudWatch Database Insights Standard mode; backups stay in us-east-1 (08 P2-23) | ADR-05, NFR-10, NFR-13, NFR-14, ARC-4, ARC-5 | Aurora Serverless v2, DynamoDB (ADR-05) |
| SQS | Retry-safe async work | FIFO `stripe-events.fifo` and `outbox.fifo` with FIFO DLQs; standard `notifications`, `ses-events` and `ops-alerts` with DLQs; standard `scheduler-dlq`. SSE-SQS, TLS-only queue policy; `ses-events` policy allows only SNS `ses-events` to send, `ops-alerts` only SNS `ops-critical` and `ops-warning` | ADR-04, ARC-6, MON-4, MON-5 | EventBridge bus: one consumer only. Standard queues for events: no per-object order (03) |
| EventBridge Scheduler | Time triggers | 7 schedules in a group (§4), `America/Halifax`, retry policy + `scheduler-dlq` | ADR-04, ARC-20 | EventBridge rules in UTC (ARC-20) |
| S3 | Files | `private` (prefixes `aid-docs/<YYYY-YYYY>/` by school year (08 P2-48), `homework/`, `student-photos/`, `tax-receipts/`, `privacy-exports/` (expire after 30 d); versioned, SSE-KMS CMK, bucket keys, noncurrent versions expire after 90 d, so a retention delete is final after 90 d), `public-media` (`media/*` public, `uploads/` expire after 1 d), `artifacts` (Lambda zips, versioned), `audit` (CloudTrail, 400-day lifecycle). BPA on all except the `media/*` policy; TLS-only policy | FR-2, FR-6, ARC-14 | One shared bucket (ARC-14) |
| Secrets Manager | Credentials | ADR-14 secrets + RDS-managed master secret; resource policies; 5-min client cache | ADR-14, NFR-18, NFR-29, ARC-1, ARC-17 | SSM SecureString (ADR-14) |
| KMS | Encryption keys | One CMK per env, single-Region (no replica, 08 P2-23), annual rotation, key policy per role | NFR-21, A-10 | AWS-managed keys only: no per-role key policy |
| SES | Outbound email | Domain identity with DKIM and custom MAIL FROM (04 N-8), configuration set `sabeel` → SNS `ses-events` (bounce, complaint, reject), account suppression list (bounce, complaint), production access requested at account creation (R-4) | FR-6, FR-13, NFR-11, MON-5 | Third-party ESP: one more vendor and secret |
| SNS | Ops alarms; SES event adapter | Topics `ops-critical` (Sev1) and `ops-warning` (Sev2), both subscribed by SQS `ops-alerts` (portal dropdown, 04 O-9); `ops-critical` also has an email subscription to one shared admin address (`TF_VAR_alarm_emails`, §10; 08 P2-12); `ses-events` → SQS `ses-events`. CMK-encrypted; the key policy trusts `cloudwatch.amazonaws.com` and `ses.amazonaws.com` (04 O-5) | ADR-04, MON-1, MON-5, NFR-19 | Email from Lambda: no alarm integration |
| CloudWatch + X-Ray | Logs, metrics, alarms, traces | Retention per A-17. Alarm set in 04 §2.4. X-Ray active on `api`, `worker`, `jobs` | MON-1, MON-6, MON-7, MON-8 | Third-party APM: cost and another vendor |
| CloudTrail | Audit | Multi-Region trail, log-file validation, S3 data events on `private`, S3 logs kept 400 days, CloudWatch Logs copy 30 d for the secret-access metric filter (04 §2.5) | NFR-24, ARC-8 | 90-day event history only (NFR-24) |
| VPC, NAT, S3 gateway endpoint | Private network | §3 | ADR-01, ARC-16, COS-2 | Interface endpoints (COS-2) |
| ACM | TLS certificate | DNS-validated cert in us-east-1 for the API domain; the validation CNAME is added by hand at the DNS provider, so the first apply waits for it (08 P2-19) | NFR-17 | — |
| AWS Budgets | Cost guard | One budget per environment, filtered by the `Environment` cost-allocation tag (activated by the payer admin, Q-28; 08 P2-25) and sized on that environment's share of the AWS credit (08 CR-1); alerts at 80 % → `ops-warning` and 100 % → `ops-critical` | NFR-25, NFR-26, COS-1, COS-4 | — |
| Amplify Hosting | Portal (not in this repo) | The existing app `Sabeel-Platform` stays in this account (us-east-1); at cutover its `main` branch gets the new API URL and Cognito pool (ADR-12, 08 P2-25) | NFR-16 | — |
| Not used | — | EventBridge bus, Step Functions, DynamoDB, RDS Proxy, ECS/Fargate, WAF, CloudFront, interface endpoints, SNS SMS (08 P2-12: dropdown + email), Route 53 (DNS stays with its provider, 08 P2-19), a second region (08 P2-23) | ADR-01, ADR-04, ADR-05, A-11 | — |

## 8. Security

### 8.1 IAM least privilege per component

Every Lambda has its own role. All roles also get `logs:CreateLogStream`/`PutLogEvents` on their own log group, X-Ray `PutTraceSegments` (`api`, `worker`), and ENI permissions scoped to the VPC (VPC functions).

| Principal | Allowed (resource-scoped) | Explicitly not allowed |
|---|---|---|
| `api` role | `rds-db:connect` as `app_api`. `GetSecretValue` on `org-key-api`, `event-destination-signing-secret` and `turnstile-secret` (08 P2-14). `sqs:SendMessage` on `stripe-events.fifo`, `outbox.fifo`, `notifications`. S3 (presign only): `PutObject`/`GetObject` on `private/{aid-docs,homework,student-photos}/*`, `GetObject` on `private/tax-receipts/*`, `PutObject`/`DeleteObject` on `public-media/uploads/*`, `GetObject`/`PutObject` on `public-media/media/*`. `kms:GenerateDataKey`/`Decrypt` on the data CMK with `kms:ViaService = s3` | Worker key, SES, any Cognito admin API, DDL |
| `worker` role | `rds-db:connect` as `app_worker`. `GetSecretValue` on `org-key-worker`. Receive/Delete/GetAttributes/ChangeMessageVisibility on the 5 queues; `SendMessage` on `outbox.fifo` and `notifications`. `ses:SendEmail` (SESv2) on the domain identity + configuration set `sabeel` with condition `ses:FromAddress` = no-reply address. `PutObject`/`GetObject` on `private/tax-receipts/*` with the data CMK via S3 | `api` key, other `private` prefixes |
| `jobs` role | `rds-db:connect` as `app_jobs`. `GetSecretValue` on `org-key-worker`. `SendMessage` on `stripe-events.fifo`, `outbox.fifo`, `notifications`. Retention (05 §7, 08 P2-9, P2-10): `s3:DeleteObject` on `private/{aid-docs,homework,student-photos,tax-receipts}/*`, `s3:PutObject`/`GetObject` on `private/privacy-exports/*` (with the data CMK via S3), `cognito-idp:AdminDeleteUser` on its pool | SES; any other S3 or Cognito action |
| `migrate` role | `rds-db:connect` as `app_migrator`. `GetSecretValue` on its database's master secret, to create the roles (CR-6 §2.1) | Everything else |
| `auth-triggers` role | `cognito-idp:ListUsers` on its own pool. During cutover only: `cognito-idp:AdminInitiateAuth` and `AdminGetUser` on the legacy pool, which is in the same account (08 P2-25) | Data stores |
| Scheduler role | `lambda:InvokeFunction` on `jobs:live`; `sqs:SendMessage` on the Scheduler DLQ. Trust has `aws:SourceAccount` | — |
| API Gateway | Resource policy on `api:live` with `SourceArn` = this API | — |
| `ci-plan` (GitHub OIDC, PRs) | Read-only + state bucket read + lock-file write | Explicit deny `secretsmanager:GetSecretValue`, `s3:GetObject` on `private` |
| `ci-apply-<env>` (GitHub OIDC, `main` + GitHub environment) | Deploy permissions limited by a permissions boundary to `sabeel-<env>-*` resources and the `Environment=<env>` tag, and no network but security groups in the account VPC (CR-5); RDS, its log groups and its managed master secret as in CR-6 §2.2; every role it creates must carry the same boundary, so staging cannot change prod, the legacy stack or Horilla (08 P2-25, 07 T-TF-07); `lambda:InvokeFunction` on `migrate`; `lambda:UpdateAlias` | Same deny as above; cannot change its own trust or boundary |
| `ci-dev` (GitHub OIDC, dev account only, `preview.yml` and nightly apply tests; CR-3) | Deploy permissions limited by a permissions boundary to `sabeel-dev-*` resources (nightly tests: `sabeel-dev-tftest-`, CR-5) and the `Environment=dev` tag, RDS as in CR-6 §2.2; every role it creates carries the same boundary | Any action outside the dev account; Organizations and billing actions |
| `ci-test` (GitHub OIDC, not for fork PRs) | `GetSecretValue` on the 3 `sabeel/ci/stripe/*` secrets (07 §5) | Every other secret; any write |
| SES (service) | `sns:Publish` on `ses-events` through the topic policy (`aws:SourceAccount`) | — |
| Humans | As today: each developer has their own admin role, managed by the owner outside this design (08 P2-27). Developers assume the break-glass role to read a secret or restore the database (CR-6 §2.3) | — |

Trust policies for the OIDC roles pin `token.actions.githubusercontent.com:sub` to the repo (GitHub's immutable subject, with the owner and repo IDs, as the repo is set to send) plus `environment:<env>` (apply) or `pull_request` (plan).

### 8.2 Secrets Manager

| Secret | Holds | Readers | Rotation |
|---|---|---|---|
| `sabeel/<env>/stripe/org-key-api` | Restricted org key, `api` permissions (ADR-06) | `api` | 180 d / staff change / suspicion; runbook in ADR-14 (Stripe documents no rotation API, 00 OQ-11) |
| `sabeel/<env>/stripe/org-key-worker` | Restricted org key, `worker` permissions | `worker`, `jobs` | Same |
| `sabeel/<env>/stripe/event-destination-signing-secret` | `whsec_…` of the org destination | `api` | 180 d, Stripe "roll secret" with overlap |
| RDS-managed master secret (`rds!db-…`) | Master user | `migrate` (CR-6 §2.1), break-glass role | RDS-managed rotation, 7 d (A-6) |
| `sabeel/ci/stripe/org-key-api`, `sabeel/ci/stripe/org-key-worker`, `sabeel/ci/stripe/org-key-harness` (one set for CI, not tied to an environment) | CI org-sandbox keys: the real `api` and `worker` shapes, and a harness key with test-only rights (00 ADR-14) | `ci-test` OIDC role | 180 d |

All secrets have resource policies that deny `GetSecretValue` to everyone except the listed readers and the break-glass role. Terraform creates them empty; values are set out-of-band. No secret is passed in Lambda environment variables, tfvars, Terraform state or GitHub (ADR-14). SnapStart restore hooks drop cached DB connections and IAM tokens; secrets reload through the 5-min cache.

### 8.3 Encryption, KMS, WAF, audit

| Area | Control [PROPOSED] | Issue / NFR |
|---|---|---|
| At rest | RDS, S3 `private`, S3 `audit`, SNS: data CMK. Secrets, SQS, `public-media`, `artifacts`, log groups: AWS-managed or service-owned keys | NFR-21, ARC-5 |
| CMK key policy | Account root for administration only. `Decrypt` for the RDS service, `api` and `worker` (S3 via-service), CloudTrail (`audit` writes), `cloudwatch.amazonaws.com` (alarm topics) and `ses.amazonaws.com` (`ses-events` topic). `CreateGrant` only for RDS (`kms:ViaService`, `kms:GrantIsForAWSResource`) to the deploy roles and the break-glass role (CR-6 §2.3). No `kms:*` wildcard grant to principals (contrast 08 R-3) | ARC-17 |
| In transit | TLS 1.2+ at API Gateway. RDS `rds.force_ssl=1` with `verify-full`. Bucket and queue policies deny `aws:SecureTransport = false`. Stripe and AWS SDKs over HTTPS | NFR-20 |
| WAF | Not used (A-11). Controls instead: stage and route throttles, JWT authorizer by default, request size limits in FastAPI, access logs, alarm on 4xx/5xx and throttle spikes. Revisit trigger in AR-3 | ARC-8, Q-18 |
| PCI | Card data only in Stripe Checkout/Elements; SAQ-A scope kept (03-stripe) | NFR-20 |
| Logging hygiene | No `log_event`; Powertools redaction of `authorization`, emails, phone, DOB, `medical_notes`; access log format excludes headers and bodies, includes `requestId`, `routeKey`, `status`, `sub` | ARC-8, API-17, STR-27 |
| Audit | CloudTrail (A-12) logs every `GetSecretValue`, KMS use and `private` object access. App audit tables for RBAC and money actions (data-model doc). Monthly review of the Stripe org security history (ADR-06 f) | NFR-24 |
| Account guardrails | Account-level S3 Block Public Access for ACLs only (`BlockPublicAcls`, `IgnorePublicAcls`); policy blocking is set per bucket, fully on for every new bucket except `public-media`, because the legacy content bucket (until switch-off) and `public-media` serve public reads through bucket policies [INFERRED: account-level `RestrictPublicBuckets` would override every bucket policy]. EBS default encryption; IAM Access Analyzer (free, external access). None is set in the account today, and all also cover the legacy stack and Horilla [CONFIRMED 2026-12-05, `accessanalyzer ListAnalyzers`, `ec2 GetEbsEncryptionByDefault`, `s3control GetPublicAccessBlock`, `ec2 DescribeVpcs`] | ARC-12, ARC-14 |

## 9. Resilience

| Objective | Target (NFR-26) | Design value [PROPOSED] | How |
|---|---|---|---|
| Availability | 99.5 % | Meets the target if NAT-AZ incidents stay rare [INFERRED from Multi-AZ RDS and regional Lambda/API Gateway/SQS] | Multi-AZ RDS, Lambdas in 2 AZs, SQS buffering |
| RPO, DB | 24 h | ≈ 5 min (PITR); no copy outside us-east-1 (08 P2-23) | PITR 14 d |
| RPO, S3 `private` | 24 h | 0 for overwrites and deletes (versioning); region loss not covered (accepted, AR-5) | Versioning |
| RTO | Owner-accepted (08 P2-22) | AZ: ≤ 2 min automatic (RDS failover). NAT AZ: ≤ 30 min manual after an admin notices (owner-accepted, 08 P2-13). Bad deploy: ≤ 5 min (alias rollback). DB corruption: ≤ 2 h (PITR to a new instance, endpoint swap). Region: no target; wait for AWS to restore us-east-1 (no second region, owner decision 08 P2-23, replacing the ≤ 24 h of P2-22) | Runbooks; quarterly restore drill (ADR-05) |

| Dependency fails | What happens | Recovery |
|---|---|---|
| RDS primary / its AZ | 60–120 s failover, `api` returns 5xx, `worker` messages retry | Automatic; alarm on `FailoverCompleted` event |
| AZ with the NAT | All VPC Lambdas lose egress (Stripe, Secrets Manager after cache, SQS, SES). Reads from RDS still work; writes commit their outbox rows and wait | Runbook: apply with `nat_az = b` (one Terraform variable; the Elastic IP is its own resource and moves to the new NAT, so Stripe key access policies keep matching [INFERRED: Elastic IPs are regional; 07 T-TF-03 checks the plan]) or wait for the AZ (AR-1, accepted by the owner, 08 P2-13). Noticed through `synthetic-failing` and `stripe-api-errors` (Sev1), which reach admins by dropdown and email without the NAT |
| Stripe API | Checkout and SetupIntent creation return 503 to the client. Outbox and event messages retry, then go to the DLQ | Redrive the DLQ after recovery; keys keep idempotency |
| Stripe event delivery / org destination disabled | No events arrive | `destination-health` alarm within 15 min; daily backfill from events list per account (30 d) |
| Cognito | No new sign-ins; tokens already issued stay valid until expiry (60 min) | Wait |
| Secrets Manager | Calls keep working for up to 5 min from cache, then fail | Wait; no fallback to env vars (by design) |
| SQS | `SendMessage` after commit fails; rows stay unsent | Sweeper re-enqueues |
| SES | `notifications` messages retry, then DLQ | Redrive |
| Scheduler | Missed invocation retries 3 times, then DLQ | Re-run the job for the date (idempotent) |
| Lambda quota / throttling | `api` 429 at more than RC 40 concurrent (≈ 600 rps at the 56 ms p50, NFR-5); SQS work waits | Raise RC within the 60-connection budget |
| Bad deployment | Errors / latency alarm | Alias back to the previous version; migrations are expand-then-contract so the old code still runs |
| Region | Full outage | Wait for AWS to restore us-east-1; backups and S3 data stay in the region. A permanent loss of the region's data is not recoverable (accepted by the owner, 08 P2-23; AR-5, 00 R-12) |

Alarm set: [04 §2.4](04-notifications-observability.md#24-slos-and-alarms) is the single list of names, thresholds, severities and runbooks (every DLQ incl. `scheduler-dlq`, destination status, rejected events, signature failures, API 5xx and p99, Lambda throttles, RDS pressure incl. connections > 50, outbox age and `dead` rows, jobs, email). Budgets alert at 80 % / 100 % (§7).

## 10. Terraform layout

```
infra/
├── .tflint.hcl                 # tflint + aws ruleset, naming and documented-variable rules
├── .checkov.yaml               # checkov config; each skip carries an in-code reason
├── global/
│   ├── bootstrap/              # once per account (legacy account: the owner as admin; dev account: `environment = "dev"`, adds the `ci-dev` role, CR-3): state bucket, GitHub OIDC provider (none today), ci-plan and ci-apply-<env> roles + per-env boundaries, account BPA (ACLs), EBS encryption, Access Analyzer, the account VPC (`modules/network`, CR-5)
│   └── org/                    # applied by the payer admin: activate the `Environment` and `Component` cost-allocation tags (Q-28); no region SCP (08 P2-26)
├── envs/
│   ├── dev/                    # on-demand per-developer stacks in the dev account (CR-3): variable `name`, smaller settings, no reserved concurrency
│   ├── staging/                # root module: terraform.tf, backend.tf, providers.tf, main.tf (module calls), variables.tf, outputs.tf, terraform.tfvars
│   └── prod/                   # same files; differences only in terraform.tfvars
└── modules/
    ├── network/                # the account VPC (CR-5, used by the bootstrap): subnets per env, IGW, one NAT, S3 endpoint, flow logs, NACLs
    ├── kms_key/                # CMK + optional replica + key policy from role ARNs
    ├── database/               # RDS instance, subnet + parameter groups, sg-db, managed master secret
    ├── identity/               # Cognito pool, app client, trigger wiring, SES sending config
    ├── lambda_function/        # function, role, log group, alias (ignore version), optional VPC config + SG, SnapStart flag
    ├── http_api/               # HTTP API, JWT authorizer, routes, throttles, custom domain + ACM, access logs
    ├── queue/                  # SQS queue + DLQ + redrive + TLS policy + DLQ alarm
    ├── scheduler/              # schedule group, schedules, role, DLQ
    ├── bucket/                 # S3 bucket with BPA, TLS-only policy, encryption, versioning, lifecycle inputs
    ├── secrets/                # empty secrets + reader resource policies
    ├── email/                  # SES identity, DKIM, MAIL FROM, configuration set, suppression settings
    ├── observability/          # SNS topic, alarms, dashboard, budget
    └── audit/                  # CloudTrail trail + audit bucket
```

| Topic | Rule [PROPOSED] |
|---|---|
| Module design | Small, single-purpose modules with no provider blocks; `terraform.tf` pins `required_version = "~> 1.14"` (≥ 1.11, ADR-09) and `hashicorp/aws ~> 6.0`; every variable has `type`, `description` and `validation` where values are bounded (e.g. `environment` in `dev`, `staging`, `prod`); every output has a description; `for_each` over maps (queues, schedules, functions), `count` only for on/off (e.g. SnapStart); local modules only, no registry modules (supply chain) |
| Style | HashiCorp style guide: `terraform fmt`, one resource purpose per name (`aws_sqs_queue.main`, `aws_sqs_queue.dlq`), lowercase underscores, files `main.tf`/`variables.tf`/`outputs.tf`/`locals.tf` |
| State | One S3 bucket per account (bootstrap), key `envs/<env>/terraform.tfstate` (dev stacks: `envs/dev/<name>/terraform.tfstate` in the dev account's bucket, CR-3), `use_lockfile = true`, `encrypt = true`, versioning, TLS-only, BPA, `prevent_destroy`. Bootstrap state stays in the same bucket under `bootstrap/` after a one-time migration |
| Variables | Non-sensitive values in committed `terraform.tfvars` (sizes, CIDRs, domain, schedule times). Alarm email addresses come from GitHub environment secrets as `TF_VAR_alarm_emails` (`sensitive = true`): the one shared admin address subscribed to `ops-critical` (08 P2-12) |
| Secrets | Never in Terraform: secrets are created empty (§8.2), RDS uses `manage_master_user_password`, Lambda env vars hold only secret names and ARNs |
| Tagging | Provider `default_tags`: `Project=sabeel`, `Environment`, `ManagedBy=terraform`, `Repository`. Per resource: `Component` (api, worker, jobs, data, network, audit) and `DataClass` (public, internal, pii, pii-minor, secret). `Project`, `Environment`, `Component` activated as cost-allocation tags (COS-4) |
| Data protection | `prevent_destroy` on RDS, `private` bucket, CMK, state bucket. RDS `deletion_protection = true`, `skip_final_snapshot = false`. Dev stacks are disposable (CR-3): `deletion_protection = false`, `skip_final_snapshot = true`. Because `prevent_destroy` cannot take a variable, the `database`, `bucket` and `kms_key` modules select a protected or an unprotected resource with a `protect` flag (`count`), true outside dev; the state buckets are always protected |
| CI (GitHub Actions) | **PR:** `fmt -check`, `validate`, `tflint --recursive`, `checkov -d infra` (fails on any unskipped finding), `terraform test` per module, app tests, build the zip once (sha256), `plan` for staging and prod with `ci-plan`, plans posted to the PR. **main:** upload the zip to staging `artifacts` → `apply` staging (`ci-apply-staging`) → invoke `migrate` → move the `live` aliases → smoke tests + Stripe org-sandbox suite → copy the same zip to prod → `plan` prod saved as an artifact → manual approval (GitHub environment `production`) → `apply` that saved plan → `migrate` → alias move → smoke test. **Nightly:** `plan -detailed-exitcode` on both envs; exit code 2 opens a drift issue (D-1 … D-11). **Preview (`preview.yml`, CR-3):** manual create or destroy of one dev stack with the `ci-dev` role; an hourly run destroys expired stacks; the nightly apply tests (07 T-TF-05) also run in the dev account |
| `terraform test` | Per module, `mock_provider "aws"` with `command = plan`: asserts BPA on, encryption set, DLQ wired with `maxReceiveCount = 5`, visibility = 6 × timeout, no `0.0.0.0/0` ingress, alias `ignore_changes`, required tags present. Root modules: plan-only tests with dev, staging and prod tfvars |
| tflint | `tflint-ruleset-aws` (invalid instance types, deprecated runtimes), `terraform_documented_variables`, `terraform_naming_convention`, `terraform_unused_declarations`, `terraform_required_version` |
| checkov | Full framework scan. Allowed skips, each with a reason in code: `public-media` public read (A-15), no WAF on HTTP API (A-11), no CMK on SQS/log groups (A-10), single NAT (A-8) |

## 11. Phase 1 issue resolution (architecture-related)

| Issue ID | Resolved by | Notes |
|---|---|---|
| ARC-1 / STR-1 / DM-1 / API-1 | ADR-06, ADR-14, §8.2 | No secret is stored as data or returned by any route; secrets are readable only by named roles |
| ARC-2 | ADR-08, §7 API Gateway | JWT authorizer on every route except an explicit allow-list; RBAC in Postgres (API doc) |
| ARC-3 / DM-26 | A-6 | IAM DB auth; master secret RDS-managed; no password in env, git or state |
| ARC-4 | A-9, ADR-05 | Connection budget 54; no login-time DB write; RDS Proxy accepted as not needed |
| ARC-5 / DM-28 | ADR-05, A-13, §10 | No DynamoDB; PITR, deletion protection, `prevent_destroy`, in-region backups (08 P2-23) |
| ARC-6 | A-1, §4 | Every async path has a retry policy, DLQ and alarm |
| ARC-7 / STR-3 / MON-3 | ADR-13, A-3, `destination-health` | One org destination; fast 200; 15-min health alarm |
| ARC-8 | A-11, A-12, A-17, §9 alarms | Alarms, access logs, tracing, retention, throttles. WAF accepted as absent (A-11, AR-3) |
| ARC-9 / STR-7 | §7 Lambda timeouts, A-4 | Webhook does no Stripe call inline; no DB on login |
| ARC-10 | A-2 | No Lambda-to-Lambda calls; outbox + SQS |
| ARC-11 | §7 API Gateway | Custom domain, `$default` stage, CORS allow-list; CORS on authorizer 401s to be verified (OQ-A8) |
| ARC-12 / COS-5 | ADR-09 | Accepted by the owner (08 P2-25, 00 R-13): staging and prod are separate deployments (own subnets in the account VPC per CR-5, DB, keys, `sabeel-<env>-` names, IAM boundaries) in the existing account, next to Horilla and the legacy stack until switch-off |
| ARC-13 | A-4 | Single identity key `sub`; no cross-store trigger writes |
| ARC-14 | A-15, §7 S3 | PII and public media split; lifecycle on uploads |
| ARC-15 | A-5, §7 Cognito | Staff MFA; one filtered `ListUsers`; triggers attached by Terraform |
| ARC-16 / ARC-21 / COS-2 | A-8 | NAT egress; all app Lambdas in the VPC; no interface endpoints |
| ARC-17 | ADR-06, ADR-14 | Legacy KMS alias and `StripeCredentials` deleted after cutover (ADR-06 e) |
| ARC-18 | ADR-01, ADR-02 | One runtime (python3.14 arm64), locked dependencies |
| ARC-19 | §10 Variables | Config in tfvars and env vars; staff recipients in DB (FR-13) |
| ARC-20 | §4 schedules | Local-time schedules, idempotent per (job, date) |
| MON-1 / NFR-19 | §9 alarm set, SNS | First monitoring; every admin sees alarms in the portal's notifications dropdown, Sev1 also by email (04 O-9, 08 P2-12) |
| MON-2 / STR-29 | §7 API Gateway | No stage in any URL |
| MON-4 | A-1 `notifications` queue | Email failures retry and alarm instead of being swallowed |
| MON-5 | A-14 | Suppression list + `ses-events` consumer + alarms (04 N-7) |
| MON-6 / COS-6 | A-17 | All log groups created by Terraform with retention |
| MON-7 / MON-8 | A-17 | X-Ray and API access logs |
| MON-9 | §8.1 | SES permission only on `worker` |
| MON-10 / D-1 – D-11 | §10 CI nightly drift plan | Terraform owns every resource, including Cognito triggers |
| MON-11 | ADR-06 e (migration) | Legacy endpoints deleted at cutover |
| MON-12 / MON-13 | Accepted | GiveWP out of scope (Q-2); no SMS sending (08 P2-12) |
| COS-1 | §7 Budgets | Budgets per environment (tag-filtered); reliance on credits accepted (cost doc) |
| COS-3 | ADR-05, A-8 | Staging is smaller (t4g.micro, NAT instance); runs 24×7 (accepted) |
| COS-4 | §10 Tagging | Accounts plus activated tags |
| COS-7 / API-17 / STR-27 | A-17, §8.3 | No full-event logging |
| COS-8 | Accepted | Amplify stays the same service and the same app in this account (separate repo; 08 P2-25) |
| REQ-1 / NFR-7 | §7 Lambda, A-9 | Quota 1,000; per-function reserved concurrency |
| REQ-2 / NFR-5 | ADR-01 SnapStart, §9 p99 alarm | Load test before go-live (00 R-1) |
| STR-13 / DM-23 / API-16 | ADR-06, ADR-09 | Separate accounts and org sandboxes; no live-key fallback exists |
| STR-26 | §8.2 | Signing-secret rotation with overlap |

## Alternatives rejected

| Alternative | Reason (1 line) |
|---|---|
| One SQS queue for all work | A poison message of one kind would hide others in a shared DLQ |
| `worker` calls Stripe synchronously from `api` for approvals | Recreates ARC-10/STR-8 |
| Interface endpoints for Secrets Manager, SQS, SES | ≈ $15/mo each per 2 AZs per env (COS-2) |
| Two NAT Gateways in prod | +$36.50/mo (incl. IPv4) for an AZ event that NFR-26 tolerates; the owner accepts single-AZ egress (AR-1, 08 P2-13) |
| REST API or CloudFront to get WAF | Against ADR-01; ~$10+/mo per env before any abuse is shown |
| CloudFront for `public-media` | Not needed at current traffic; not justified by any FR/NFR |
| Cognito PostConfirmation writes Postgres | Trigger would need VPC + DB access (ARC-13 pattern) |
| Running Alembic from the `jobs` role | Gives a scheduled, Stripe-capable role DDL rights |
| Terraform workspaces or one root with `-var-file` per env | ADR-09 prefers explicit per-env roots |
| Registry modules (e.g. community VPC/RDS) | Extra supply-chain surface for a small, stable set of resources |
| AWS Backup plans | RDS PITR and automated backups cover NFR-13 with fewer moving parts |
| Separate staging and prod accounts | Rejected by the owner: two deployments in one account (08 P2-25) |
| One new account for both deployments | Rejected by the owner: the existing account is used (08 P2-25) |
| Cross-Region backup copy and multi-Region key | Rejected by the owner: no second region (08 P2-23) |
| ca-central-1 for the Canadian preference (Q-16) | Rejected by the owner: everything stays in us-east-1 (08 P2-23) |

## Risks

| ID | Risk | Mitigation |
|---|---|---|
| AR-1 | Single NAT: losing its AZ stops all egress, including Stripe, SQS and Secrets Manager. **Accepted by the owner (08 P2-13)** | Runbook to switch `nat_az` (≤ 30 min after notice; same Elastic IP); outbox keeps writes durable; the alarms still reach admins (SNS email and the `ops-alerts` feed need no NAT); revisit if an AZ event happens |
| AR-2 | SnapStart restore with VPC and IAM DB tokens: stale connections or tokens after restore | Restore hook resets the SQLAlchemy engine; load test (00 R-1) |
| AR-3 | No WAF; Q-18 spike cause unknown | Access logs now show the cause; if abuse appears, put CloudFront + WAF in front of the HTTP API (new ADR) |
| AR-4 | (Closed 2026-12-05, 08 P2-23: there is no cross-Region backup to verify.) | — |
| AR-5 | No copy of RDS or S3 `private` outside us-east-1 (08 P2-23) | Accepted by the owner (00 R-12): a region outage waits for AWS; parents can re-upload documents |
| AR-6 | (Closed 2026-11-15) A-7 and A-13 were accepted into ADR-01 and ADR-05 (00 CR-2) | — |
| AR-7 | All AWS calls go through NAT, adding $0.045/GB processing (Price List, us-east-1, 08 §1) | Traffic is small (NFR-2); S3 uses the gateway endpoint; NAT alarms in 04 §2.4 |

## Open Questions

| ID | Question |
|---|---|
| OQ-A1 | (Resolved 2026-12-05, 08 P2-12: every admin sees alarms in the portal's notifications dropdown; Sev1 also emails one shared admin address; no SMS.) Who receives ops alarms (no on-call today, NFR-19)? Is SMS wanted? |
| OQ-A2 | (Resolved 2026-12-05, 08 P2-20: `America/Halifax`.) ADR-04 set `America/Toronto`, but the charity address is Halifax (`template.yaml:3095`). Should schedules use `America/Halifax`? |
| OQ-A3 | (Resolved 2026-12-05, 08 P2-19: DNS stays with its provider outside AWS; its manager adds the records by hand from Terraform outputs.) DNS host for `sabeelcenter.ca` (00 OQ-2): decides ACM validation and who creates the `api.` record |
| OQ-A4 | (Resolved 2026-12-05, 08 P2-23: it moves to the new `sabeel-prod` account, in us-east-1 like everything else.) Does the Amplify app stay in the legacy account or move to `sabeel-prod`? Superseded 2026-12-05 by 08 P2-25: both deployments are in the legacy account, so the existing app stays where it is. |
| OQ-A5 | (Resolved 2026-12-05: no region SCP, 08 P2-26; human access stays as today, each developer with their own admin role, 08 P2-27; the payer admin can activate cost-allocation tags, Q-28.) Is IAM Identity Center enabled in the Organization, and can the payer admin apply `global/org` (tags, region SCP)? |
| OQ-A6 | (Resolved 2026-12-05, 08 P2-22: yes, the §9 values are the targets.) RTO targets are not in NFR-26; are the §9 values acceptable? |
| OQ-A7 | (Resolved 2026-12-05 by evidence, not an owner question: the legacy prod pool's only app client, "Sabeel Platform", allows `ALLOW_USER_AUTH`, `ALLOW_USER_SRP_AUTH` and `ALLOW_REFRESH_TOKEN_AUTH`, not the admin password flow [CONFIRMED, `cognito-idp ListUserPools`, `ListUserPoolClients`, `DescribeUserPoolClient`, us-east-1]. [PROPOSED] the migration runbook adds a second app client to the legacy pool for the trigger only (`ALLOW_ADMIN_USER_PASSWORD_AUTH`, no secret), leaves the portal's client unchanged, and removes it with the legacy stack.) Can the legacy pool's app client enable `ADMIN_USER_PASSWORD_AUTH` for the migrate-user trigger (same account since 08 P2-25)? |
| OQ-A8 | (Verification item, not an owner question: staging.) Do HTTP API CORS settings add CORS headers to JWT-authorizer 401 responses? Verify in staging (ARC-11) |

## Requests to other docs

Status after the 2026-11-15 review ([10-review-log.md](10-review-log.md)).

| Doc | Request | Status |
|---|---|---|
| 00-decisions | ADR-01: add the `migrate` function (A-7). ADR-05: add the data CMK and cross-Region backup replication to ca-west-1 (A-10, A-13). ADR-14: add the RDS-managed master secret (both envs) and the CI key(s) (staging) to the table. ADR-04: confirm the time zone (OQ-A2) | Done in 00 CR-2; time zone resolved 2026-12-05 (08 P2-20); the cross-Region copy was dropped 2026-12-05 (08 P2-23) |
| Data model | DB login roles `app_api`, `app_worker`, `app_jobs`, `app_migrator` and their grants; `app_user.cognito_sub` unique (JIT, A-4); `outbox.enqueued_at` for the sweeper; `task` table (emails, receipts, placement, account verification); `job_run (job, run_date)` unique | Done in 05, except `task`: replaced by outbox `domain` ops and `notification` rows (A-1 changed) |
| API | Allow-list of unauthenticated routes (at least `POST /v1/stripe/events` and public catalogue reads), per-route throttles, CORS origins; approval returns 202 | Done in 02 §2, C-14, C-19 |
| Stripe | Thin-event handler list per queue; `GET /v1/account` verification inside the `tasks` path (5.5) | Done: all 22 types on `stripe-events.fifo` (03 §10); verification is the outbox op `account_verify` (5.5) |
| Security | Break-glass procedure (human access stays as today, 08 P2-27); checkov skip list (§10); key-policy review; how staff TOTP is enforced when `api` has no Cognito admin permissions (§8.1) | Open: no Security doc yet; carried in the 10-review-log hand-off register |
| Ops/Monitoring | Thresholds for the §9 alarm set; runbooks: NAT AZ switch, DLQ redrive, alias rollback, PITR restore, quarterly restore drill (in-region, 08 P2-23) | Thresholds done (04 §2.4, now the single list); runbooks beyond 04's runbook column carried in the 10-review-log hand-off register |
| Cost | Add ≈: CMK $1/mo per env (+ $1 replica in prod), cross-Region backup storage and transfer, 1–2 extra secrets ($0.40 each), CloudTrail S3 data events, X-Ray, VPC flow logs (REJECT), API access logs, Database Insights Standard mode (verify that it has no charge) | Done in 08 §1–2; the replica key and cross-Region backup were dropped 2026-12-05 (08 P2-23) |
| Migration | Migrate-user trigger reads the legacy pool in the same account (08 P2-25); ETL runs through `migrate` (or peering, §3 CIDRs) | Open: no Migration doc yet; carried in the 10-review-log hand-off register |
| Testing | `terraform test`, tflint and checkov gates (§10); SnapStart restore test | Done in 07 T-TF-01…06, T-ARC-05 |
| Front end | Access tokens; new API domain; publishable key from responses (00) | Other repo; listed in 02 §5 and carried in the 10-review-log hand-off register |

## 12. Container diagram image

[img/01-container.drawio](img/01-container.drawio) is a simplified draw.io version of §2 that uses the AWS4 icon set and numbered steps. It leaves out ACM, Budgets, and the artifacts and audit buckets. It passes the diagram skill's validator. No PNG is included because the draw.io desktop CLI is not installed here. To export one: `drawio -x -f png -o docs/proposed/img/01-container.png docs/proposed/img/01-container.drawio`.

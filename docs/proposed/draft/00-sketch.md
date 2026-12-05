# 00 – Architecture sketch (scratch)

**Scratch draft, not binding.** Derived only from [00-decisions.md](../00-decisions.md) (ADR-01..12). The real diagrams come later. All **[PROPOSED]**. PNG version: `00-sketch.png`.

How to read: **solid** edge = stated or directly implied by an ADR. **Dashed** edge or node = my assumption or a gap (listed under each diagram). One environment is drawn (prod); staging has the same shape (ADR-09).

## 1. System view

```mermaid
flowchart LR
  subgraph EXT["External, outside the AWS account"]
    client["Client<br/>browser"]
    cf["Cloudflare DNS<br/>sabeelcenter.ca"]
    legacy["Legacy Cognito pool<br/>cutover only"]
    givewp["GiveWP / WordPress"]
    ops["Operators<br/>subscribers TBD"]
    subgraph STRIPE["Stripe, 3 separate accounts"]
      stD["donations<br/>shared with GiveWP"]
      stP["programs<br/>membership"]
      stS["schools<br/>tuition"]
    end
  end

  subgraph AWS["AWS account, ca-central-1, one environment shown"]
    subgraph OUT["Outside the VPC, managed services"]
      portal["Portal front end<br/>Amplify hosting"]
      apigw["API Gateway HTTP API<br/>JWT authorizer, route throttles"]
      cognito["Cognito user pool<br/>Essentials, staff MFA"]
      trig["Lambda auth-triggers<br/>PreSignUp, migrate-user"]
      sqs["SQS work queues<br/>+ DLQs"]
      sched["EventBridge Scheduler"]
      sm["Secrets Manager<br/>Stripe keys, webhook secrets"]
      s3p["S3 private<br/>aid documents, versioned"]
      s3m["S3 public-media"]
      ses["SES"]
      cw["CloudWatch alarms"]
      sns["SNS<br/>ops alarms"]
    end

    subgraph NOTUSED["Decided against at launch, not provisioned"]
      bus["EventBridge bus"]
      sfn["Step Functions"]
      proxy["RDS Proxy"]
      ddb["DynamoDB"]
    end

    subgraph VPC["VPC"]
      subgraph PUB["Public subnet"]
        nat["NAT Gateway<br/>staging: NAT instance"]
      end
      subgraph PRIV["Private subnets"]
        subgraph FN["Lambda, python3.14, arm64, zip"]
          api["api<br/>FastAPI + Mangum<br/>SnapStart in prod"]
          worker["worker"]
          jobs["jobs"]
        end
        rds[("RDS PostgreSQL 18<br/>Multi-AZ in prod")]
      end
    end
  end

  client -->|"static app via HTTPS"| portal
  client -.->|"api hostname via DNS lookup"| cf
  cf -.->|"CNAME target via DNS record"| apigw
  client -->|"credentials, MFA code via Cognito user pool API"| cognito
  cognito -->|"sign-up and migration events via Lambda trigger"| trig
  trig -.->|"legacy password check via legacy pool API"| legacy
  client -->|"REST request + access token via HTTPS"| apigw
  apigw -.->|"token validation via JWKS"| cognito
  apigw -->|"request + verified claims via Lambda proxy event"| api

  api -->|"SQL, permission checks via psycopg 3 TLS + IAM auth token"| rds
  worker -->|"status-guarded updates via psycopg 3"| rds
  jobs -->|"reconciliation reads and writes via psycopg 3"| rds

  api -->|"webhook event ids, outbox ids via SQS SendMessage"| sqs
  jobs -.->|"unsent outbox rows via SQS SendMessage"| sqs
  sqs -->|"messages via SQS event source mapping"| worker
  sched -->|"time triggers via Scheduler Lambda invoke"| jobs

  FN -->|"Stripe API calls via HTTPS egress"| nat
  nat -->|"charges, subscriptions, re-fetch via Stripe REST API"| STRIPE
  STRIPE -->|"signed webhook events via HTTPS POST"| apigw
  givewp -.->|"donation objects via Stripe API"| stD
  FN -.->|"API keys, webhook secrets via GetSecretValue"| sm

  api -->|"presigned URLs via S3 SDK"| s3p
  client -.->|"document bytes via presigned HTTPS URL"| s3p
  client -.->|"public images via S3 HTTPS"| s3m
  worker -->|"receipts, emails via SES API"| ses

  sqs -->|"DLQ depth metric via CloudWatch"| cw
  cw -->|"alarm via alarm action"| sns
  sns -.->|"alert via email or SMS"| ops

  classDef external fill:#f5f5f5,stroke:#666,color:#222
  classDef unused fill:#fff,stroke:#999,color:#777,stroke-dasharray:4 3
  class client,cf,legacy,givewp,ops,stD,stP,stS external
  class bus,sfn,proxy,ddb unused
```

**Unclear or assumed (by ADR)**

| ADR | Gap or assumption | How the sketch shows it |
|---|---|---|
| 01, 04 | SQS topology is not specified. I assume several logical queues (outbox, webhook events, notifications), each with a DLQ. | One `SQS work queues + DLQs` node |
| 01 | VPC Lambdas reach Stripe, SQS, SES, Secrets Manager, S3 and Cognito only through NAT: ADR-01 rules out interface endpoints and no S3 gateway endpoint is decided. | Only Stripe traffic is drawn through NAT. The AWS-service edges go direct to keep the picture readable. |
| 01, 09 | NAT type per environment (NAT Gateway in prod, t4g.nano instance in staging) appears only in the summary table, not in the ADR text. | Node label |
| 01, 08 | PreSignUp phone check (FR-14) needs data, but `auth-triggers` is outside the VPC and cannot reach RDS. No data source is named. | Not drawn, no edge |
| 08, 12 | The migrate-user trigger must verify passwords against something. I assume the legacy pool, which also needs cross-account access and a password flow other than SRP. | Dashed edge to legacy pool |
| 01, 11 | Which function receives Stripe webhooks is not stated. I assume `api`, on a route without the JWT authorizer. | Edge from Stripe to API Gateway |
| 11 | Nothing says how outbox rows reach SQS. I assume `api` enqueues after commit, plus a `jobs` sweeper for rows that failed to send. | Dashed `jobs` to SQS edge |
| 04 | Scheduler targets and the job list are not given. I assume direct Lambda invocation of `jobs` (daily charges, reconciliation, sweeper). | Solid edge, jobs not named |
| 04 | ADR-04 says time zone `America/Toronto`, but the charity is in Halifax (`template.yaml:3095`). | Not shown, flagged for the doc |
| 04 | Bus and Step Functions are "only when needed" and none is needed at launch. | `Decided against` group, no edges |
| 04, 05 | SNS is "ops alarms (MON-1)". Alarm sources and subscribers are unspecified, and ADR-05 says there is no on-call. I assume CloudWatch alarms (DLQ depth at least). | `ops` node marked TBD |
| 05 | How `public-media` is served is unspecified (direct S3 read vs CDN). No CDN is in the ADRs. | Dashed direct edge |
| 05 | RDS Proxy and DynamoDB are rejected. | `Decided against` group |
| 02, 09, 12 | No path is decided for Alembic migrations or the ETL into a private RDS from CI or a laptop. | Not drawn |
| 06 | No ADR names SES (only R-4 mentions its sandbox). I assume SES sends emails and receipts. | `worker` to SES edge |
| 06 | The donations account is shared with GiveWP. I draw GiveWP calling Stripe directly; its events reach the webhook endpoint and get a 200 and are ignored. | Dashed edge |
| 09 | Cloudflare is DNS only here. Proxy vs DNS-only is not decided. Which AWS account holds prod is still an owner decision. | Dashed DNS edges |
| 08, 12 | The portal is assumed to be a browser app on Amplify (separate repo) that signs in directly against Cognito, not through the API. | Client to Cognito edge |

## 2. One typical request (read with a bearer token)

```mermaid
sequenceDiagram
  autonumber
  participant C as Client
  participant CG as Cognito
  participant GW as API Gateway
  participant A as api Lambda
  participant DB as RDS PostgreSQL

  C->>CG: Sign in, credentials + MFA code
  CG-->>C: Access token, refresh token
  C->>GW: GET /resource, Bearer access token
  Note over GW: JWT authorizer checks signature, expiry, client_id
  alt token invalid
    GW-->>C: 401
  else token valid
    GW->>A: Invoke, request + verified claims
    A->>DB: One transaction, resolve app_user by sub, check permission, query
    DB-->>A: Rows
    alt permission denied
      A-->>GW: 403
    else allowed
      A-->>GW: JSON response
    end
    GW-->>C: Response
  end
```

**Unclear or assumed (by ADR)**

| ADR | Gap or assumption |
|---|---|
| 08 | Sign-in goes straight from the client to Cognito, not through the API. |
| 08 | "Postgres permissions per request" is ambiguous: DB roles or app tables. I assume app tables (admin-built roles, FR-11/12), read in the same transaction as the query. |
| 08 | A user with no `app_user` row yet: not stated. `auth-triggers` cannot write Postgres, so I assume the row is created on the first API call. |
| 08 | 401 comes from API Gateway and 403 from the app. Not stated, but follows from the authorizer and per-request RBAC. |
| 01, 05 | The cold start (SnapStart restore) and the DB reconnect with a fresh IAM auth token are not drawn. |
| 02 | Mangum event translation is inside the `api` box. |

## 3. One payment (client-initiated, one-off)

```mermaid
sequenceDiagram
  autonumber
  participant C as Client
  participant A as api Lambda
  participant DB as RDS PostgreSQL
  participant S as Stripe
  participant Q as SQS
  participant W as worker Lambda
  participant M as SES

  C->>A: POST /payments, access token + Idempotency-Key
  A->>DB: One transaction, pending payment + outbox row with deterministic key
  A->>S: Create payment session, Idempotency-Key from outbox row
  S-->>A: Client secret or checkout URL
  A-->>C: 201, client secret or checkout URL
  C->>S: Confirm payment, card details go to Stripe only
  S->>A: POST webhook, signed event
  A->>DB: Verify signature, insert stripe_event, PK dedups retries
  A->>Q: Enqueue event id
  A-->>S: 200 right away
  Q->>W: Deliver message
  W->>S: Re-fetch the object from Stripe
  W->>DB: One transaction, status-guarded update, receipt number
  W->>M: Send receipt email
  Note over Q,W: Failures retry, then go to the DLQ and raise an alarm
```

**Unclear or assumed (by ADR)**

| ADR | Gap or assumption |
|---|---|
| 11 | ADR-11 sends money through outbox, SQS and then Stripe (async), but a client payment needs a Stripe object returned in the same request. I assume session creation is a synchronous call outside the DB transaction, with the outbox row as the retry intent, and that scheduled and server-initiated charges (and refunds) go through the async outbox path. This is the biggest gap in this flow. |
| 11 | What picks up the outbox row if the synchronous Stripe call fails (`jobs` sweeper vs an immediate SQS message) is unstated. |
| 06 | The server picks the Stripe account (donations, programs or schools) from the product. Shown as a single `Stripe`. |
| 06, 11 | Card entry is assumed to go straight from the client to Stripe (Checkout or Elements). No ADR says which. |
| 01, 11 | The webhook is received by `api` and answered 200 before the re-fetch, which the `worker` does. The re-fetch is not done in the request. |
| 11 | Whether the receipt email goes from the `worker` directly or via a notification queue is unstated. I assume directly. |
| 11 | Recurring invoices (subscriptions) skip steps 1 to 6 and start at the webhook. Dunning and refunds are deferred to the Stripe doc (STR-16, STR-21). |
| 06 | Events from GiveWP objects on the donations account get a 200 and are ignored. Not drawn. |

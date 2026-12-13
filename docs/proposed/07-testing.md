# 07 – Testing (target system)

Binding: [00-decisions.md](00-decisions.md) (ADR-03, 06, 07, 09, 11, 13). Inputs: [02-api](02-api.md), [03-stripe](03-stripe.md) (failure matrix F-nn → T-STR-nn), [04-notifications-observability](04-notifications-observability.md), [06-backend-structure](06-backend-structure.md), [01-architecture](01-architecture.md), [07-requirements](../current/07-requirements.md). [05-data-model.md](05-data-model.md) §6a gives the non-Stripe transitions and [05-data-model.dbml](05-data-model.dbml) the constraints; names follow 00 "Canonical names" (reconciled 2026-11-15, CR-2). Everything is **[PROPOSED]**.
Skills used: wshobson `python-testing-patterns`, `async-python-patterns`, `uv-package-manager`; HashiCorp `terraform-test`.

## Decisions

| # | Decision [PROPOSED] | Rationale (1 line) | Traces to |
|---|---|---|---|
| T-1 | pytest is the only runner. Terraform tests use `terraform test`; load tests use k6 | One command per language, one report each | ADR-02, ADR-09 |
| T-2 | Real PostgreSQL 18 (Testcontainers) in every integration and system test; the database is never mocked | The risks are constraints, locks and transactions, which a mock cannot show | ADR-11, ADR-07 c, DM-10 |
| T-3 | Stripe is tested at three tiers: a **fault-injecting transport** on every PR; the **CI org sandbox** (4 accounts) for payment behaviour; the **staging org sandbox** with the real org destination for the deployed path | Only the sandbox proves Stripe's behaviour; only staging proves R-9 | ADR-06, ADR-13, 00 R-9 |
| T-4 | Tests that need an independent expectation are **generated from the specs**: the permission table (02 §2), the state diagrams (03 §4 and 05 §6a, parsed from the Mermaid), the constraint list (05 DBML, ADR-07 b), the key permissions (03 §3.2) and the route list | A test that reads the code under test proves nothing; the doc is the oracle | 02 C-16, 03 D-4 |
| T-5 | Two account invariants run in **every** test: every Stripe request carries `Stripe-Context` equal to the account of the flow's purpose (and never `Stripe-Account`), and rows bound to the other accounts are unchanged afterwards | Isolation is checked everywhere, not only in one suite | NFR-28, NFR-30, ADR-07 L6 |
| T-6 | Concurrency tests run against the real ASGI app and Postgres with parallel requests (pytest-asyncio as the driver) | The app is sync (06 B-2); the races are in the database | ADR-11, DM-10, STR-22 |
| T-7 | Mutation testing (mutmut) on the payment and idempotency code, with a must-kill list | Coverage does not show that an assertion would catch a wrong amount | NFR-23, STR-22 |
| T-8 | The NFR-26 latency verdict comes from a load test on **prod**, before cutover (owner, 08 P2-47), with synthetic data deleted before the first rehearsal, `NOTIFICATIONS_MODE=log` and the Stripe-calling routes excluded. Those routes have their own target, p99 < 3 s (08 P2-15), measured on staging | SnapStart and the t4g.small Multi-AZ database exist only in prod (ADR-01, ADR-05) | NFR-5, NFR-26, REQ-2 |
| T-9 | Every Terraform module has plan-only unit tests with mocked providers; a few modules have nightly apply tests | Plan tests are cheap; apply tests prove wiring that a plan cannot (01 §10) | ADR-09, 01 §10 |

## 1. Framework and tools

| Tool | Reason (1 line) |
|---|---|
| pytest, pytest-randomly, pytest-xdist | Runner; random order exposes shared state; parallel units |
| pytest-asyncio | Driver for parallel requests in concurrency tests (the app itself stays sync) |
| httpx + `ASGITransport` | Calls the FastAPI app in-process; a small wrapper injects the API Gateway `aws.event` claims so the real auth dependency runs |
| Testcontainers (Postgres 18) | Same major version as RDS; one container per session, one database per test cloned from a migrated template |
| moto (in-process `mock_aws`) | SQS, S3, SES v2, Secrets Manager, Cognito; no emulator container (ADR-03 rejected LocalStack) |
| Fault-injecting Stripe transport (own, in `tests/fakes`) | Plugs in at the SDK's HTTP client, so it sees real headers, can script 402/409/429/5xx and timeouts, and records every request |
| Stripe sandboxes + Stripe CLI (`listen`, `trigger`, `events resend`) | Real Stripe behaviour, real thin events and replays; test clocks for dunning |
| Playwright + a static harness page | Drives embedded Checkout and the Payment Element in test mode, because they cannot be completed through the API [UNKNOWN: see OQ-T2] |
| Schemathesis | Black-box fuzzing from `openapi.json`, in-process on every PR and against staging nightly |
| oasdiff | Breaking-change gate on the spec (02 C-15) |
| Hypothesis (incl. stateful) | Convergence of out-of-order events, outbox exactly-once, pagination, discount arithmetic |
| pytest-cov (branch) + `coverage combine` | One coverage figure across unit, property, integration and local system runs |
| mutmut | Mutation score on payments; scoped so it finishes nightly |
| k6 | Open-model arrival rates and pass/fail thresholds on p99 and error rate; the one non-Python tool |
| `terraform test`, tflint, checkov | Module tests per the `terraform-test` skill (`*_unit_test` plan with `mock_provider`, `*_integration_test` apply); lint; policy scan (01 §10) |
| time-machine, syrupy, Faker | Frozen clock for the 1 h, 23 h and 24 h rules; snapshots of templates (04 N-5); synthetic PII (no real data in tests) |
| import-linter, pip-audit, gitleaks | Layer rules, dependency audit, secret scan (06 §5) |

## 2. `tests/` layout, fixtures, data

```
tests/
├── conftest.py              # markers (unit, integration, contract, system, load); autouse fixtures: clock, Stripe invariant checker, `other-accounts-untouched` check, log canary capture
├── factories/               # builders (make_user(role), make_program, make_student, make_application, make_stripe_account(purpose), …); every builder of a Stripe-linked row requires an explicit account (CR-3 G-2)
├── fakes/                   # FakeStripeTransport (script, fault injection, recording), InMemoryQueue, FakeMailer, FrozenClock, ApiGatewayScope
├── data/                    # recorded thin-event payloads, golden discount tables from financial_service, canary PII and PAN, API Gateway v2 sample events
├── oracles/                 # independent expectations: permission matrix (02 §2), state-diagram parser (03 §4, 05 §6a), expected constraints (05 DBML), key permissions (03 §3.2), alarm list (04 §2.4)
├── unit/
│   ├── domain/              # transition tables, discounts, key builders, cursor codec, money
│   ├── services/            # use cases against fakes
│   ├── adapters/            # Stripe gateway headers, error mapping, retry rules
│   └── architecture/        # import-linter, route walk, Op ↔ handler, no async def, import-time budget, settings guards
├── property/                # Hypothesis: event convergence, outbox state machine, pagination, discounts, key formats
├── integration/
│   ├── db/                  # migrations, constraints, grants, FK indexes, query plans
│   ├── api/                 # httpx + Postgres: FR journeys, authz matrix, idempotency, pagination, account isolation, concurrency
│   ├── workers/             # SQS handlers via moto, jobs, outbox, event handlers, notifications
│   └── aws/                 # S3 presign, SES, Secrets Manager, Cognito triggers
├── contract/
│   ├── openapi/             # Schemathesis config, oasdiff wrapper
│   └── stripe_events/       # thin-event fixtures and the nightly drift check against the sandbox
├── system/
│   ├── harness/             # static page that mounts Checkout and the Payment Element for Playwright
│   ├── local/               # compose stack + CI org sandbox: money paths, failure matrix, account isolation, permissions
│   └── staging/             # deployed staging + staging org sandbox: smoke, org destination, auth, SES simulator, game days
└── load/                    # k6 scripts and thresholds

infra/modules/<module>/tests/    # *_unit_test.tftest.hcl (plan, mock_provider) and *_integration_test.tftest.hcl (apply, nightly)
infra/envs/{staging,prod}/tests/ # plan-only root tests with each environment's tfvars
```

| Topic | Rule |
|---|---|
| Database per test | The session migrates once (this is T-MIG-01); each test gets `CREATE DATABASE … TEMPLATE`, so concurrency tests can commit for real and tests never share rows |
| Fixtures | `three_accounts` (one active registry row per purpose, `donations`, `membership` and `school`, pointing at fake `acct_` ids or at the CI sandbox accounts; CR-3 G-2) · `login_as(role)` · `stripe` (recording transport) · `clock` · `queues` · `outbox_worker` |
| Factories | Plain builder functions returning ORM rows, with no implicit default Stripe account: forgetting the account is a `TypeError`, not a wrong-account row |
| Account isolation | T-5 invariants run through autouse fixtures. `other-accounts-untouched` hashes the rows bound to the other accounts before and after each money-path test and fails on any change |
| Test data | Synthetic only (seeded Faker). Stripe objects carry `metadata.run_id` and `env=ci`; a nightly janitor deletes CI objects older than 24 h and test clocks after each test |
| Identity | `ApiGatewayScope` wraps the app and injects the `aws.event` authorizer claims (`sub`), the same place Mangum puts them in production |

## 3. Definitions

| Level | Definition here | Environment | Box |
|---|---|---|---|
| **Unit** (U) | One module, no network, no database, no Docker. Pure domain code, services against fakes, the Stripe gateway against the fake transport | Runner | White: imports internals |
| **Integration** (I) | Several real components: the ASGI app or a queue handler, real Postgres, in-process AWS (moto), the fake Stripe transport. Calls go through HTTP or queue messages | Runner + Docker | Both: rows say which |
| **Contract** (C) | Our public promises and Stripe's: `openapi.json` against the app, our thin-event fixtures against Stripe | Runner (+ sandbox for drift) | Black: only the spec and the wire |
| **System, local** (Sys-L) | The whole app (compose: `api`, `worker`, Postgres, `stripe listen`) with real Stripe sandbox accounts | Runner + Docker + CI org sandbox | Black through HTTP and Stripe; White when a row reads the DB |
| **System, staging** (Sys-S) | The deployed staging stack with the real org destination, Cognito and SES | Staging AWS + staging org sandbox | Black |
| **Load** (L), **Infra** (INF) | k6 against a deployed stack; Terraform plan and apply tests | Prod or staging; runner or the staging deployment | Black (L); White (INF) |
| **Rehearsal** (R) | Steps of the cutover runbook (ADR-12) on a prod copy inside the prod deployment, in each rehearsal and once before the real freeze | Prod deployment | Black |

**Black-box** = observable only through HTTP responses, queue messages, Stripe wire requests, emails and metrics. **White-box** = reads the database, calls internals or patches.

## 4. Test catalogue

Legend: **FT** fault-injecting transport · **SB** CI org sandbox · **PW** Playwright harness · **TC** Stripe test clock · **CLI** Stripe CLI · **I + Sys-L** = the same ID runs at both levels (integration on every PR, sandbox when the Stripe tier runs). Card numbers, decline codes and evidence strings are those in 03 §13.

### 4.1 Functional requirements

| ID | Level | Box | What it verifies | Req / issue | Tooling |
|---|---|---|---|---|---|
| T-FR-01 | I | B | First authenticated call creates `app_user` from `sub` and the `email` claim, or links the migrated row with that email (CR-7); the Pre Token Generation trigger adds `email` only when verified; `/me` read and patch; roles cannot be written through the profile | FR-1, API-2, A-4 | pytest, httpx |
| T-FR-02 | Sys-S | B | Real Cognito pool: sign-up, sign-in, staff TOTP; the authorizer accepts an access token, rejects an ID token and an expired one with the gateway body | FR-1, ADR-08, 02 C-8 | pytest, boto3 |
| T-FR-03 | I | B | Parent journey: add child → apply → SetupIntent returns `client_secret` + `publishable_key` → attach card (valid ≥ 90 days, else 422) → submit → waitlist and two notification rows | FR-2, FR-13 | httpx, FT |
| T-FR-04 | I | B | Aid application: presigned upload and download, ownership 404, approve with % → 202 operation + repricing outbox rows; school year (08 P2-41): linking an aid request of another year → 422 `aid_wrong_year` (and the FK rejects a direct insert), a second live request for the same year → 409 `duplicate`; the upload key sits under the request's school-year folder (08 P2-48) | FR-2, FR-5, FR-10 | moto S3 |
| T-FR-05 | Sys-L | B | Enrolment on sandbox: save card → approve → book-fee off-session PaymentIntent → tuition subscription created now and deferred → events → statuses | FR-2, FR-3, FR-5, U-6, U-8 | SB, CLI |
| T-FR-06 | I | B | Book fees: own list, checkout session, 409 when paid, staff mark-paid and exempt. Cancellation request: create, approve (202 → Stripe cancel through the outbox), deny. Attendance list | FR-3, FR-5 | httpx, FT |
| T-FR-07 | I | B | School setup CRUD (programs, terms, schedules, classrooms, discounts); program create → 202 and `stripe_sync` pending → done; price change creates a new Price and archives the old; delete refused when referenced | FR-4, U-10, STR-31 | httpx, FT |
| T-FR-08 | I | B | Teacher assignment creates the teacher record; a Teacher sees only own classrooms, classes and attendance | FR-4, FR-12 | httpx |
| T-FR-09 | I | B | Admin enrolment: manual enrollment, `capacity_full` 409, move, waitlist place/cancel/reset, delete blocked by a live subscription, attendance PUT replaces; two sessions of one classroom on one day with different start times are allowed, the same start time → 409 (08 P2-43) | FR-5 | httpx |
| T-FR-10 | I | W | Approve is atomic: enrollment activation and outbox rows in one transaction; a second approve → 409 `invalid_state` and no new rows | FR-5, STR-8 | httpx, SQL |
| T-FR-11 | I | B | Donation checkout: amount inside min/max and `cad`, server-side price, quantity bounds, `return_path` allow-list | FR-6, API-6, API-8, API-14 | httpx, FT |
| T-FR-12 | Sys-L | B | On the `donations` account: one-off, recurring and 3DS donation → events → attempt `succeeded` → receipt + email; the portal shows only the caller's customer | FR-6, FR-8, STR-12 | SB, PW, CLI |
| T-FR-13 | Sys-L | B | Scheduled donation: the job creates due items → off-session PaymentIntent → success or failure email; a double job run charges once | FR-6, FR-8, STR-10 | SB, CLI |
| T-FR-14 | I | B | Subscriptions: donation amount change inside min/max (202), membership `amount_fixed` 409, cancel and resume, membership cancel needs approval | FR-6, FR-7, API-8 | httpx, FT |
| T-FR-15 | I | B | Tax receipts only for app-created donations; yearly aggregate 202 → PDF attached; GiveWP and WordPress objects marked `ignored`; receipt numbers stay sequential | FR-6, Q-3, STR-32, DM-7 | httpx, FT |
| T-FR-16 | I | B | Org content: products, categories (incl. the banner change, 08 P2-28), partners CRUD; 409 when referenced; one active membership product; public GETs hide stats and account | FR-7, API-18 | httpx |
| T-FR-17 | I | B | Membership: apply → approve (`pending_payment`) → checkout on `membership`; `active` comes only from a Stripe event; no route writes membership status; withdraw (08 P2-44) from `submitted` and `pending_payment` expires an open Checkout Session first and answers 409 when it has already completed | FR-9, FR-7, API-4 | httpx, FT |
| T-FR-18 | Sys-L | B | Membership checkout on the sandbox, plus a subscription created directly in Stripe without `sabeel_ref`: mirrored as `origin=external`, raises a finding and grants no membership (08 P2-2). The cutover link of legacy WordPress subscriptions is tested in the Migration rehearsal | FR-9, C-1, STR-32 | SB, PW |
| T-FR-19 | U | W | Discount rules equal golden values copied from `financial_service` (teacher, sibling tiers, aid); attach and detach per program; a new type is added by registering one class | FR-10, R-5 | pytest |
| T-FR-20 | I | B | RBAC: create a role from permissions, only `rbac.manage` assigns, revocation applies on the next request; a role limited to program types (08 P2-42) lists and acts only on rows of its programs (others 404), rows tied to no single program need an unscoped role, grants from two roles add up, and a limited role with a permission outside `school.*` → 422 `permission_not_scopable` | FR-11, ADR-08, Q-13 | httpx |
| T-FR-21 | I | B | School recipient lists (`/school/settings`) CRUD; an application submit mails exactly the `application_submitted` list; a tuition alert goes to `tuition_payment_alerts`, a donation or membership alert to `payment_alerts` | FR-13, 04 N-6 | httpx, moto SES |
| T-FR-22 | I | B | PreSignUp reads the phone from the `phone_number` user attribute only, the portal's only location (00 OQ-4); duplicate and missing are rejected; one `ListUsers` call with `Limit 1` | FR-14, A-5 | moto Cognito |
| T-FR-23 | I + Sys-L | B | Account registry: register → pending → worker verification → active; each failure reason (`id_mismatch`, `mode_mismatch`, `charges_disabled`, `country`, `currency`, `duplicate`, `not_in_org`); deactivate needs acknowledgement of open subscriptions; reactivation re-verifies. Sandbox: real `GET /v1/account` for each CI account and the publishable-key probe | FR-15, NFR-27, AC-4, 03 §3.4 | FT, SB |
| T-FR-24 | Sys-L | B | Events from each of the 3 registered CI accounts update only that account's rows (the unregistered 4th account: T-STR-28) | FR-16, ADR-13 | SB, CLI |
| T-FR-25 | I | B | Every job is registered and runs once per (job, date); a second invoke is a no-op; `JobCompleted` is emitted; waitlist placement from the outbox `placement` op is idempotent | FR-8, ADR-11 | moto SQS |
| T-FR-26 | I | B | Notification rows 1–10 and 13–24 of 04 §1.3 (incl. the `payment_alerts` staff list, school and org level): one row per trigger in the same transaction, dedupe key, template snapshot in each locale (customer templates `en` and `ar`, Arabic HTML `dir="rtl"`, CI fails when one is missing; locale from `app_user.email_locale` or `guest_locale`, 08 P2-37), suppression list honoured, `NOTIFICATIONS_MODE` off, log and live | FR-2, FR-5, FR-6, NFR-31, 04 N-1…N-10 | syrupy, moto SES |
| T-FR-27 | Sys-S | B | SES mailbox simulator: success, bounce, complaint update the row and `email_suppression` | MON-5, 04 N-7 | pytest, boto3 |
| T-FR-28 | I | B | Below the line: announcements, references, polls (vote once, member-only), Ramadan public GET, `content.manage` | BTL, API-7 | httpx |
| T-FR-29 | I + Sys-S | B | Guest donation (08 P2-14): `POST /v1/public/checkout-sessions` with a valid Turnstile test token creates a `mode=payment` session on `donations` with no Customer and `guest_email` set; an invalid or reused token → 403; a recurring or non-donation product → 422; the route throttle answers 429; the receipt goes to the guest email with the Checkout billing name and address; `GET /v1/public/checkout-sessions/{id}` returns the status only and 404 for a signed-in attempt | FR-6, REV-09, 08 P2-14 | httpx, FT, Turnstile test keys, org sandbox |
| T-FR-30 | I | B | Children's health data (08 P2-17): adding a student with medical notes but no medical consent → 422; consent stores time and wording version; withdrawing it clears the notes, and withdrawing photo consent deletes the photo; each change writes `student.consent_changed`. `medical_notes` is returned to the child's guardians, Admin, SchoolAdmin and the child's teachers only (Accounting and other teachers get the field omitted). A staff aid-document download writes `aid_document.url_issued`; viewing medical notes writes no audit row | NFR-21, NFR-22, REV-32 | httpx, FT |

### 4.2 API, authorization, account isolation

| ID | Level | Box | What it verifies | Req / issue | Tooling |
|---|---|---|---|---|---|
| T-API-01 | C | B | Fuzzing of every route, positive and negative data, response-schema conformance, and "every 4xx and 5xx is problem+json" | 02 C-7, C-15 | Schemathesis |
| T-API-02 | C | B | `openapi.json` equals the generated spec; `oasdiff breaking` against `main` is empty | 02 C-15 | oasdiff |
| T-API-03 | I | B | Problem body shape for every error class; validation errors never echo input; Stripe errors give fixed text | 02 C-7, API-17 | httpx, FT |
| T-API-04 | I | B | Idempotency: replay returns the stored body with `Idempotent-Replayed`; changed body 422; in-flight 409 + `Retry-After`; missing 400; failures not stored; the key row rolls back with the business row. For checkout and SetupIntent (key committed before the Stripe call): a duplicate gets 409 while `in_flight`, and a retry takes over after the expiry; `lock_timeout` applies only to the key insert, so a `FOR UPDATE` wait is not reported as in-flight | NFR-23, API-11, 02 C-9 | httpx, FT, time-machine |
| T-API-05 | I + P | B | Cursor pagination: no duplicate or gap while rows are inserted; limit 101 → 422; a tampered cursor → 400 and never reaches other rows; filter-hash mismatch 400 | 02 C-11, API-15 | httpx, Hypothesis |
| T-API-06 | I | B | `ETag`/`If-Match`: 412 on mismatch, 428 when missing | 02 C-9a, DM-3 | httpx |
| T-API-07 | U | W | Route walk: every route has `require()` or is in `PUBLIC_ROUTES`; every POST has the idempotency dependency except the two exempt; `x-permission` is in the spec; the latency route class is `stripe` for exactly the 11 routes of 02 API-R2 (08 P2-15, P2-44) | 02 C-16, API-R1 | pytest over `app.routes` |
| T-API-08 | I | B | The Lambda handler with real API Gateway v2 events: request id, claims, route template in the log, unknown route 404, base64 body | 02 C-18, ADR-01 | pytest, event samples |
| T-API-09 | I | B | `POST /v1/stripe/events`: 400 bad signature, 200 recorded rejects, 503 when the DB is down, 200 duplicate; the signature still verifies after the middleware for a body with non-ASCII text | 03 §6, F-12, F-37 | httpx |
| T-API-10 | I | B | Uploads: the server picks the key prefix, the client never sends a key, size and type limits | 02 C-17, API-12 | moto S3 |
| T-AUZ-01 | I | B | Generated matrix: 7 roles (Admin, SchoolAdmin, Accounting, Committee, Teacher, signed-in, anonymous) × every route (no scope: one school, 08 P2-7; plus a SchoolAdmin role limited to Weekend, 08 P2-42). Expectations come from the 02 §2 table kept in `oracles/`; spot check: Committee gets 403 on `/v1/school/students` (08 P2-16) | FR-11, FR-12, 02 C-16 | pytest, service stubs |
| T-AUZ-02 | I | B | For every `self` route, parent B gets 404 on parent A's ids | API-9, 02 C-4 | httpx |
| T-AUZ-03 | I | B | Out of scope → 404; no permission anywhere → 403 | 02 C-4 | httpx |
| T-AUZ-04 | I | B | Revoking a role or permission takes effect on the next request | ADR-08 | httpx |
| T-AUZ-05 | Sys-S | B | Through the real gateway: only the 11 public routes answer without a token; the rest return the gateway 401; `/docs` and `/openapi.json` are off | 02 C-8, C-15 | httpx |
| T-TEN-01 | U | W | No path, query, header or body field in `openapi.json` names an account or a context | NFR-29, ADR-07 L1 | pytest |
| T-TEN-02 | U | W | The resolver maps every subject to its purpose's account: tuition, book fees and application SetupIntents → `school`; donations → `donations`; membership → `membership`; no other path reaches Stripe | NFR-30, ADR-07 L1, 03 E-1 | pytest |
| T-TEN-03 | U | W | `StripeGateway` refuses a raw string, a non-`active` row (except the two verify ops) and a row of the wrong mode | ADR-07 L3, 03 E-2 | pytest |
| T-TEN-04 | I | W | Same-account FKs (05 §3 layer 4): an attempt, subscription, refund or dispute that references another account's customer, product, attempt or subscription is rejected; the worker never changes a row's `stripe_account_ref` | ADR-07 L4, 03 E-3 | psycopg |
| T-TEN-05 | I | B | An event from account A whose `sabeel_ref` names a row bound to account B is `ignored`, with a `cross_account` metric; lookups use `(account, object)` | ADR-07 L5, 03 E-4 | FT |
| T-TEN-06 | I | W | The autouse invariant: every recorded Stripe request carries `Stripe-Context` of the flow's purpose and never `Stripe-Account` | NFR-28, NFR-30, F-30 | FT |
| T-TEN-07 | Sys-L | B | Account-isolation suite on `donations`, `membership` and `school`: for each money path (program create, checkout, SetupIntent, off-session charge, subscription, cancel), objects are created only under the purpose's account (retrieval under another context is `resource_missing`), and a request naming another account's object gets 404 | NFR-30, ADR-07 L6, F-31 | SB |
| T-TEN-08 | I | W | One active account per purpose (partial unique index); the worker uses the stored ref | ADR-07 b, c | psycopg |

### 4.3 Stripe failure matrix (IDs from 03 §13)

| ID | Level | Box | What it verifies | Req / issue | Tooling |
|---|---|---|---|---|---|
| T-STR-01 | Sys-L | B | F-01 on-session decline: attempt stays `open`, `last_decline_code` stored, session usable | F-01, STR-16 | PW, SB |
| T-STR-02 | I + Sys-L | B | F-02 off-session decline: PaymentIntent id read from the 402; attempt `failed`; book fee `payment_failed`; payer notification row; no automatic retry | F-02, STR-17 | FT, SB |
| T-STR-03 | Sys-L | B | F-03 insufficient funds: as F-02; renewals left to Smart Retries | F-03 | SB, TC |
| T-STR-04 | I + Sys-L | B | F-04 expired card: handled; the daily job flags saved cards expiring within 90 days; update-card link | F-04 | FT, SB |
| T-STR-05 | Sys-L | B | F-05 wrong CVC: inline error only, nothing written | F-05 | PW, SB |
| T-STR-06 | I + Sys-L | B | F-06 authentication required off-session: `requires_action`; pay-now link; superseded PaymentIntent cancelled through the outbox; first tuition invoice `incomplete` for 23 h, then `incomplete_expired` | F-06, STR-17 | FT, SB, TC |
| T-STR-07 | I + Sys-L | B | F-07 processing error: new attempt after 1 h, at most 2, then the F-02 path | F-07 | FT, time-machine, SB |
| T-STR-08 | I | B | F-08 429 or `lock_timeout`: SDK retries with the same key, then queue backoff; `api` answers 503 + `Retry-After`; state unchanged | F-08 | FT |
| T-STR-09 | I | B | F-09 timeout, unknown outcome: same key and frozen request for up to 23 h; then lookup by `sabeel_ref`; link it or `gen+1` | F-09, STR-8 | FT, time-machine |
| T-STR-10 | I | B | F-10 5xx cached by key: treated as indeterminate; lookup after 5 min; not found → `gen+1` | F-10 | FT |
| T-STR-11 | I | B | F-11 outage: payment routes 503, other routes unaffected, outbox backs off up to 1 h, recovers without manual action | F-11, NFR-8 | FT |
| T-STR-12 | I + Sys-L | B | F-12 DB down while events arrive: 503 so Stripe retries; processed after recovery; beyond 3 days the gap-fill covers it | F-12 | FT, CLI `events resend` |
| T-STR-13 | I + Sys-L | W | F-13 duplicate events: PK conflict and queue dedup, no second effect | F-13, STR-6 | FT, CLI `events resend` |
| T-STR-14 | I + P | W | F-14 out-of-order: every permutation of a subscription's events converges to Stripe's latest state; stale input ignored with `stale_transition` | F-14, STR-18 | Hypothesis, FT |
| T-STR-15 | I + Sys-S | B | F-15 missing event or disabled destination: gap-fill inserts the missing events; the 15-min health check emits 0 and alarms | F-15, MON-3 | FT; staging org sandbox |
| T-STR-16 | I | B | F-16 double submit: parallel POSTs give one attempt and the same `client_secret` | F-16, STR-22 | asyncio, httpx |
| T-STR-17 | Sys-L | B | F-17 partial refund: refund row, `amount_refunded`, receipt cancelled and replaced for the net amount, an issued yearly combined receipt listing it voided and reissued (08 P2-34), book fee `partially_refunded`, email | F-17, STR-21 | SB, CLI |
| T-STR-18 | Sys-L | B | F-18 full refund: receipt void, an issued yearly combined receipt listing it voided and reissued (08 P2-34), book fee `refunded`, subscription untouched | F-18, STR-21 | SB, CLI |
| T-STR-19 | I + Sys-L | B | F-19 refund failed: effects reversed, staff alert | F-19 | FT, CLI `trigger` |
| T-STR-20 | Sys-L | B | F-20 dispute opened (chargeback and inquiry cards): row, receipt on hold, staff email with the due date | F-20, STR-21 | SB |
| T-STR-21 | Sys-L | B | F-21 dispute won (`winning_evidence`): hold released | F-21 | SB |
| T-STR-22 | Sys-L | B | F-22 dispute lost (`losing_evidence`): receipt void, an issued yearly combined receipt listing it voided and reissued (08 P2-34), book fee `disputed_lost`, totals net | F-22 | SB |
| T-STR-23 | Sys-L | B | F-23 `past_due` with a test clock: one email per (invoice, attempt count); membership kept | F-23, STR-16 | SB, TC |
| T-STR-24 | Sys-L | B | F-24 `unpaid`: tuition notifies the parent and the school admin, enrolment unchanged (08 P2-32); a membership `unpaid`, if seen, ends the membership; a donation or membership subscription `canceled` after retries stops it (08 P2-33) | F-24 | SB, TC |
| T-STR-25 | Sys-L | B | F-25 `canceled`: membership ends at `ended_at`; request closed; admin notified | F-25 | SB, TC |
| T-STR-26 | I | W | F-26 amount or currency mismatch: Stripe's outcome stored, `needs_review`, effects held | F-26 | FT |
| T-STR-27 | U + I | W | F-27 the version constant equals the SDK's built-in version; a response with another version raises a metric and the outbox row goes `dead`; banned patterns fail the build | F-27, STR-5, STR-23 | `check_stripe_version.py`, FT |
| T-STR-28 | I + Sys-L | B | F-28 unknown account: 200, `rejected_unknown_account`, alarm metric; the 4th sandbox account is deliberately unregistered (CR-3 P3-4). Then the same account is put on the ignore list: 200, `ignored_account` metric, no row, no alarm; registering it returns 409 `account_ignored` (08 P2-5) | F-28, ADR-13 | FT, SB |
| T-STR-29 | I | B | F-29 pending or deactivated account: 200, rejected, no state change; alarm if a deactivated account still has open subscriptions | F-29 | FT |
| T-STR-30 | U | W | F-30 the gateway refuses a call without context; the recording transport shows both headers on every request in the whole suite | F-30, NFR-28 | pytest, FT |
| T-STR-31 | I + Sys-L | B | F-31 account mismatch: FK or parent-link error, `cross_account` alarm, 403 or 409 | F-31 | = T-TEN-04/05/07 |
| T-STR-32 | I + Sys-L | B | F-32 account unreachable: after 3 failures `pending (unreachable)`, outbox paused, checkout 409. The sandbox variant registers an account outside the org to learn the real error shape | F-32, OQ-S6 | FT, SB |
| T-STR-33 | I + Sys-L | B | F-33 revoked or invalid org key: reload the secret once, then 503 and outbox paused; events are still accepted | F-33 | FT, SB (invalid key) |
| T-STR-34 | I + Sys-L | B | F-34 permission denied: `dead`, not retried, `StripePermissionError`; the same key works after the fix | F-34 | FT, SB (under-scoped key) |
| T-STR-35 | I + Sys-L | B | F-35 idempotency error: no retry, no new key, row `dead`; a real 400 from the sandbox for the same key with other parameters | F-35 | FT, SB |
| T-STR-36 | I | B | F-36 409, key in use: wait, then retry with the same key | F-36 | FT |
| T-STR-37 | I | B | F-37 invalid signature: tampered body, wrong secret, stale timestamp → 400 | F-37 | FT, CLI (wrong secret) |
| T-STR-38 | I | W | F-38 second succeeded attempt for one subject → `needs_review` and a finance alert | F-38, STR-22 | FT |
| T-STR-39 | Sys-L | B | F-39 abandoned Checkout: expiring the session gives `canceled` | F-39 | SB |
| T-PERM-01 | Sys-L | B | The whole Sys-L suite runs with the real `api` and `worker` restricted-key shapes; any 403 fails the build | ADR-06 a, 03 §3.2 | SB |
| T-PERM-02 | Sys-L | B | Never-granted list: the `api` key gets 403 on PaymentIntent, refund and payout calls; the `worker` key gets 403 on refund writes and destination writes | ADR-06 a, c | SB |
| T-REC-01 | I | B | R-1 gap-fill inserts missing events from the watermark minus 48 h and enqueues them | 03 §9, STR-3 | FT |
| T-REC-02 | I | B | R-2 and R-6: non-terminal rows are synced forward only; `pending` rows with no Stripe id after 24 h are linked or cancelled | 03 §9 | FT, time-machine |
| T-REC-03 | I | B | R-3, R-4 and R-5: mirror gaps, refunds and disputes upserted; backward differences, orphans and amount mismatches raise findings, not changes | 03 §9, STR-2 | FT |
| T-REC-04 | I | B | R-7: stuck outbox rows are re-enqueued; `dead` rows are counted | 03 §9 | moto SQS |
| T-REC-05 | I | B | R-8 and R-9: 3 consecutive health failures → `pending`; rejected-event counts alarm | 03 §9 | FT |

### 4.4 State machines, concurrency, outbox

| ID | Level | Box | What it verifies | Req / issue | Tooling |
|---|---|---|---|---|---|
| T-SM-01 | U | W | Each Stripe machine (attempt, subscription, refund, dispute, account connection) accepts every edge of its 03 §4 diagram (parsed from the Mermaid) | 03 D-4 | pytest |
| T-SM-02 | U | W | Every (state, target) pair not in the diagram is rejected and leaves the row and `version` unchanged; terminal states absorb | 03 D-4 | pytest, parametrize |
| T-SM-03 | P | W | `apply()` is forward-only, idempotent (twice = once) and tolerates stale input | STR-18 | Hypothesis |
| T-SM-04 | I | W | Transitions are status-guarded in SQL (`UPDATE … WHERE status = expected`): a stale writer updates 0 rows under concurrent writers | ADR-11 | psycopg |
| T-SM-05 | U | W | An unknown Stripe status (a new dispute status) is stored raw and alerts, never crashes | 03 §4 | pytest |
| T-SM-06 | U | W | Outbox, `stripe_event` and notification statuses: all edges accepted, all others rejected | 05 DBML, 03 §8, 04 N-3 | pytest |
| T-SM-07 | U | W | Student application, enrollment, waitlist entry, book fee, membership application, cancellation request, aid application, donation schedule item: all valid and all invalid transitions. Oracle: 05 §6a and the action routes in 02 §3 | 02 C-1 | pytest |
| T-SM-08 | I | B | Every action route (`POST …/{verb}`) called from each wrong state returns 409 `invalid_state` and changes nothing; generated from the route list and T-SM-07 | 02 C-1, C-7a | httpx |
| T-SM-09 | U | W | The automatic `active → pending (unreachable)` transition after 3 failed health checks | 03 §4 | pytest |
| T-CON-01 | I | B | N parallel enrollments for k seats: exactly k succeed, the rest 409 `capacity_full` | DM-10, NFR-12, ADR-11 | asyncio, httpx |
| T-CON-02 | I | B | The same `Idempotency-Key` ×20 in parallel: one business row, one outbox row, identical responses | NFR-23, 02 C-9 | asyncio, httpx |
| T-CON-03 | I | B | Different keys, same subject (double submit): one live attempt (`uq_attempt_live_product`, `…_book_fee`, `…_schedule_item`) | STR-22, F-16 | asyncio, httpx |
| T-CON-04 | I | B | Parallel approve of one application: one 202, the rest 409, one outbox row | FR-5 | asyncio, httpx |
| T-CON-05 | I | W | One duplicate event delivered ×20 in parallel: one `stripe_event` row and one effect | STR-6, F-13 | threads, FT |
| T-CON-06 | I | W | Two different events of one object in parallel: serialised by the lock; the final state is Stripe's latest | STR-18, F-14 | threads, FT |
| T-CON-07 | I | W | The same outbox message delivered twice at once: one claim wins; if both reach Stripe they use one key | ADR-11 | threads, FT |
| T-CON-08 | I | W | Two `jobs` invocations for one (job, date): one runs | ADR-11, STR-9 | threads |
| T-CON-09 | I | B | Concurrent registration of one account, or of two active accounts for one purpose: one wins | ADR-07 b | asyncio, httpx |
| T-CON-10 | I | B | Deactivate vs concurrent checkout: the checkout fails 409 or the attempt is cancelled; none stays open on a deactivated account | 03 §3.4, E-2 | asyncio, httpx |
| T-CON-11 | I | B | The same `If-Match` ×N: exactly one 200, the rest 412 | 02 C-9a, DM-3 | asyncio, httpx |
| T-CON-12 | I | B | Withdraw vs approve on one application: exactly one wins, state is consistent | ADR-11 | asyncio, httpx |
| T-CON-13 | I | W | Waitlist placement of one entry by SQS redelivery and an admin click at once: one enrollment | FR-8 | threads |
| T-OBX-01 | I | W | State change and outbox row commit or roll back together (a failure injected after each insert) | ADR-11, NFR-12, STR-8 | psycopg |
| T-OBX-02 | I | B | Repeating a request creates 0 new outbox rows (`dedupe_key` unique) | NFR-23 | httpx |
| T-OBX-03 | I | W | Crash points: before commit; after commit before the queue send; after send before claim; after the Stripe call before settle; after the effect before `done`. On retry each effect happens once and the sweeper repairs unsent rows | ADR-11, NFR-12, 03 §8 | FT, crash hooks |
| T-OBX-04 | I | W | `stripe_call` retries reuse the same `Idempotency-Key` and a byte-identical frozen request; `gen` rises only after "proven not executed" | 03 §5, NFR-23 | FT |
| T-OBX-05 | I | W | A `domain` effect commits atomically with `done` | 03 §8 | psycopg |
| T-OBX-06 | I | B | Resending an email renders identical bytes (same receipt number, same attachment hash) | 03 §8, R-S3 | FakeMailer |
| T-OBX-07 | P | W | Stateful model with random duplicates, reorderings, crashes and retries: every `dedupe_key` effect applied exactly once, at most one Stripe object per key | ADR-11, STR-6 | Hypothesis |
| T-OBX-08 | I | W | `paused` while the account is not active; `dead` after 8 attempts or a non-retryable error; alarm metrics emitted | 03 §8 | FT |
| T-OBX-09 | Sys-L | B | One key replayed against Stripe returns the same object (one PaymentIntent, Subscription, Customer) | ADR-11, NFR-23 | SB |

### 4.5 Non-functional requirements

Not tested because they are as-is observations used as the load profile: NFR-1, 3, 6, 9, 16.

| ID | Level | Box | What it verifies | Req / issue | Tooling |
|---|---|---|---|---|---|
| T-LOAD-01 | L | B | 5 rps for 30 min, request mix of NFR-3, Stripe-calling routes excluded: p99 < 1 s, 0 5xx (08 P2-15) | NFR-2, NFR-5, NFR-26 | k6 |
| T-LOAD-02 | L | B | 38 rps for 60 s after 30 min idle (the measured peak minute): 0 Lambda throttles, 0 5xx, p99 < 1 s, RDS connections ≤ 56 | NFR-4, NFR-7, NFR-10, REQ-1, 01 A-9 | k6, CloudWatch |
| T-LOAD-03 | L | B | Ramp to 50 rps (the stage throttle): above it the answer is 429, never 5xx; RDS CPU < 80 % | 02 C-14, NFR-4 | k6 |
| T-LOAD-04 | L | B | 30 forced cold starts (`force_cold_start.py` changes the configuration between samples): first-request latency reported separately; target < 1 s with SnapStart | NFR-5, REQ-2, 00 R-1 | k6, script |
| T-LOAD-05 | L | B | The 11 Stripe-calling user routes of 02 API-R2 (08 P2-44) on staging with the org sandbox: p99 < 3 s per route (08 P2-15) | 02 API-R2 | k6 |
| T-LOAD-06 | L | B | A burst of 1,000 thin events: oldest queue message < 5 min, DLQ 0 | FR-16, 04 SLO | k6, CLI |
| T-LOAD-07 | I | W | Data seeded at 10× the measured volume: hot routes use indexes (EXPLAIN) | NFR-14, DM-18 | psycopg |
| T-NFR-01 | I | B | The queue send fails: the commit succeeds and the sweeper re-enqueues within 5 min | NFR-8, 01 A-2 | moto, FT |
| T-NFR-02 | Sys-S | B | Prod game day: forced RDS failover; `api` 5xx ≤ 120 s; no lost outbox rows; the alarm fires | NFR-26, 01 §9 | AWS CLI, k6 |
| T-NFR-03 | I | B | Secrets Manager unreachable: calls work for ≤ 5 min from cache, then fail closed; no env fallback | ADR-14, 01 §9 | moto, time-machine |
| T-NFR-04 | Sys-S | B | Alias rollback ≤ 5 min and the previous code runs on the new schema | NFR-26, 01 A-16 | AWS CLI |
| T-NFR-05 | Sys-S | W | Quarterly PITR restore to a new instance: row counts and `alembic_version` match; the RPO evidence is recorded | NFR-13, NFR-26 | AWS CLI, psycopg |
| T-NFR-06 | I | W | `audit_event` is written in the same transaction as the action (rolled back with it); the app role has INSERT and SELECT only | NFR-24, 04 §2.5 | psycopg |
| T-NFR-07 | I | B | A request carrying canary PII and a card-like number: no canary in logs (including keys added with `append_keys` and formatted tracebacks), none in `audit_event`; the OpenAPI has no card fields | NFR-20, NFR-21, MON-6 | httpx, log capture |
| T-NFR-08 | I | W | No Stripe key anywhere: no column that can hold one; `scan_secret_patterns.py` finds 0 matches in the database and the logs after the suite | NFR-18, NFR-29, STR-1, ARC-1 | script |
| T-NFR-09 | INF | W | Custom domain with no stage in the URL; `GET https://api.<domain>/v1/health` works | NFR-17, STR-29 | terraform test, httpx |
| T-NFR-10 | INF | W | Every regional resource is in us-east-1; no resource, backup or key replica in another region (08 P2-23) | NFR-22 | `terraform show -json` |
| T-NFR-11 | INF | W | A budget exists with 80 % and 100 % alerts | NFR-25 | terraform test |
| T-NFR-12 | INF + Sys-S | W | Every alarm of 04 §2.4 exists with an explicit `treat_missing_data`, an SNS alarm action and an OK action; monthly: `SetAlarmState` on one Sev1 alarm, then check the shared admin mailbox and the portal dropdown (08 P2-12) | NFR-19, MON-1 | terraform test, AWS CLI |
| T-NFR-13 | I | W | Retention (08 P2-9): with a frozen clock, housekeeping anonymises a student 7 years after the last enrolment ends (and not one day earlier, nor while an application or enrolment is live), nulls the personal columns and the free-text notes, deletes the photo object, and keeps attendance, application and money rows; aid documents and their S3 objects go 7 years after the aid's school year, homework 7 years after `class_date`; a second run changes nothing | NFR-21, NFR-22, REV-11 | psycopg, moto S3 |
| T-NFR-14 | I | W | The `privacy_export` job (operator-run from the runbook) for a family returns every row about the parent and their children (profile, applications, aid decisions, enrolments, attendance, payments) and nothing about another family | NFR-22, REV-11 | pytest |
| T-NFR-15 | I | W | Money retention (08 P2-10): with a frozen clock, rows of a tax year end + 7 years are deleted in FK order (receipt PDFs too) and newer ones are not; a live subscription and its references survive; `receipt_counter` stays; the app roles cannot DELETE `audit_event` directly and `purge_audit` refuses a cutoff inside 7 years; a profile meeting every condition is anonymised and its Cognito user deleted (moto), one that signed in recently is not | NFR-22, NFR-24, REV-11 | psycopg, moto |
| T-NFR-16 | I | W | Alerts feed (08 P2-12): SNS-shaped messages on `ops-alerts` (CloudWatch ALARM, then OK; an RDS event; a Budgets text alert) each add one `ops_alert` row with the topic's severity; a redelivered message adds nothing. `GET /v1/admin/alerts?view=active` lists the firing alarm with its runbook and drops it after OK; Admin and SchoolAdmin get 200, every other role 403. No field holds an email address or a name | NFR-19, MON-1, 04 O-9 | pytest, moto SQS, httpx |
| T-NFR-17 | Sys-S | B | Observation (CR-3 G-8): the account's SES sending quota and maximum send rate (`sesv2 GetAccount`) cover 10× the 04 §1 email volume, and production access is on; recorded before each prod promotion | NFR-11, 04 N-8 | AWS CLI |

### 4.6 Migrations, architecture, Terraform

| ID | Level | Box | What it verifies | Req / issue | Tooling |
|---|---|---|---|---|---|
| T-MIG-01 | I | W | `alembic upgrade head` from an empty Postgres 18 as `app_migrator`: one head, and `alembic check` finds no difference from the models | ADR-02, ADR-05 | Testcontainers |
| T-MIG-02 | I | W | The migrated schema matches the DBML table by table (every DBML table exists, no other table; CR-3 G-6), and the expected constraints exist: composite FKs, partial uniques, CHECKs (05 DBML, ADR-07 b) | ADR-07 | pg_catalog |
| T-MIG-03 | I | W | Every foreign key has a supporting index | DM-18 | pg_catalog |
| T-MIG-04 | I | W | Grants: no runtime role can run DDL; `audit_event` is INSERT and SELECT only; each role reaches only its tables | 01 A-6, 04 §2.5 | pg_catalog |
| T-MIG-05 | I | W | Previous release's schema plus seed data (`scripts/seed_local.py`, CR-6 §2.4), then upgrade; the previous release's integration tests pass on the new schema (expand-then-contract) | 01 §9 | Testcontainers |
| T-MIG-06 | R | B | Legacy backup before the freeze: an RDS snapshot, on-demand backups of all 15 DynamoDB tables and copies of the S3 buckets exist, and a test restore into a scratch target matches row and object counts. There is no rollback, so this is the only way back to the old data | ADR-12, 08 P2-8 | AWS CLI |
| T-MIG-07 | I | W | ETL consent rule (08 P2-17, P2-18): a legacy student with notes and a consented application keeps them with version `legacy-application`; one without loses its notes and photo, and the dry-run report counts such students | NFR-22, 05 §9 | pytest, Testcontainers |
| T-MIG-08 | I | W | ETL gender mapping (08 P2-45): fixtures with Hafiz Boys/Girls enrolments yield the expected mapping; under 90 % agreement stops the ETL; contradicting children are listed | 05 ETL, OQ-D2 | Testcontainers |
| T-MIG-09 | I | W | ETL aid documents (08 P2-48): fixture objects attach to the parent's latest request made before their upload time; one older than every request goes to the newest and is listed; keys land under the year folder | 05 ETL, OQ-D7 | Testcontainers, moto S3 |
| T-MIG-10 | R | B | Discount replay (08 P2-49): the read-only job prices every live tuition subscription with the new code in the prod deployment and lists each difference from what Stripe charges today; zero unexplained differences before go-live | R-5, FR-10 | job, Stripe reads |
| T-MIG-11 | I | W | ETL `dependants` (CR-3 G-8): each valid legacy dependant becomes one `student` with its `student_guardian` row; an existing (guardian, first, last, date of birth) is skipped; malformed items become ETL findings; a second ETL run adds no row | NFR-15, 05 ETL, OQ-D4 | Testcontainers |
| T-ARC-01 | U | W | import-linter contracts of 06 §2.1 hold | 06 B-3 | import-linter |
| T-ARC-02 | U | W | The `Op` enum, the handlers and both key builders correspond one to one; `ops_table` agrees with `permissions.py` (03 §3.2) | 06 B-5, B-7 | pytest |
| T-ARC-03 | U | W | No `async def` in `app/` except the `raw_body` dependency and `app/api/middleware.py` (CR-7 P7-3); `auth_triggers` imports only `boto3` and the standard library; the import-time budget of `api` holds | 06 B-2, REQ-2 | pytest, `-X importtime` |
| T-ARC-04 | U | W | Settings guards: staging and prod reject password auth; an env value shaped like `sk_`, `rk_` or `whsec_` aborts startup | ADR-14 | pytest |
| T-ARC-05 | U | W | A Stripe write inside an open transaction raises `WriteInTransaction`; the after-restore hook drops the pool and caches | STR-8, 06 B-R2 | pytest |
| T-ARC-06 | I | W | One connection per request: a dependency that holds a connection while the service opens its own fails within `pool_timeout`; the real `require()` does not hold one | 06 B-R3, 01 A-9 | pytest, Testcontainers |
| T-TF-01 | INF | W | Per-module plan tests with `mock_provider`: Block Public Access, encryption, DLQ `maxReceiveCount` 5, visibility 6 × timeout, no `0.0.0.0/0` ingress, alias `ignore_changes`, required tags | 01 §10 | terraform test |
| T-TF-02 | INF | W | Each bounded variable has an `expect_failures` test (`environment` is `dev`, `staging` or `prod`, dev `name` is 2–12 lowercase letters, …) | 01 §10 | terraform test |
| T-TF-03 | INF | W | Root plans with each tfvars: reserved concurrency sums to ≤ 56 connections; SnapStart only in prod; NAT type per account (bootstrap, CR-5); a plan with `nat_az = b` replaces only the NAT, its route and the Elastic IP association, and the Elastic IP keeps its address (08 P2-13); HTTP API throttles; every secret has a resource policy | 01 A-8, A-9, ADR-14 | terraform test |
| T-TF-04 | INF | W | tflint (aws ruleset, naming, documented variables, unused declarations, required version) and checkov (listed skips only) report 0 findings | 01 §10 | tflint, checkov |
| T-TF-05 | INF | B | Nightly apply tests in the dev account (CR-3) under a throwaway `sabeel-dev-tftest-` prefix (CR-5), with the `ci-dev` role: `queue` (a poison message reaches the DLQ), `scheduler` (a schedule invokes `jobs`), `secrets` (a non-reader role is denied) | ADR-04, ADR-14 | terraform test, AWS CLI |
| T-TF-06 | INF | W | Nightly `plan -detailed-exitcode` on both environments; exit code 2 opens a drift issue | D-1 … D-11 | terraform |
| T-TF-07 | INF | W | The `ci-apply-staging` role, and a role created under its boundary, are denied every write to `sabeel-prod-*` resources, to resources tagged `Environment=prod`, and to legacy and Horilla resources | ARC-12, 00 R-13 (08 P2-25) | `iam simulate-principal-policy` |

## 5. Coverage, tiers, environments

| Scope | Line | Branch | Extra gate |
|---|---|---|---|
| `app/domain/**` | 100 % | 100 % | Each `pragma: no cover` is reviewed |
| Payments: `domain/payments`, `services/payments`, `adapters/stripe`, `services/_idempotent.py`, outbox code | 95 % | 95 % | mutmut score ≥ 85 % and the must-kill list (transition tables, key builders, amount and currency checks, account guard) has no survivors |
| `services/**` (rest), `workers/**` | 90 % | 90 % | |
| `api/**` | 90 % | 85 % | Every route is hit by T-AUZ-01 and T-API-01 |
| `db`, `repositories` | 90 % | 80 % | |
| `entrypoints/auth_triggers.py` | 100 % | 100 % | |
| Whole `app/` (combined unit, property, integration, Sys-L) | 92 % | 88 % | |
| Terraform | | | Each module has at least one unit test file; each `validation` has an `expect_failures` run |

Per-package thresholds are separate `coverage report --include=… --fail-under` calls, because coverage.py has one global gate.

| Tier | When | Contents |
|---|---|---|
| Pre-commit | Local | ruff, format, import-linter, gitleaks, `terraform fmt` |
| **PR** | Every push | Static checks; unit; property (100 examples, fixed seed); integration; contract (Schemathesis 25 examples per operation, oasdiff, spec diff); Terraform unit tests, tflint, checkov, plan; zip build. **Sys-L** also runs when the PR touches `app/adapters/stripe`, `services/payments`, `domain/payments`, `workers`, `migrations`; it is serialised by a GitHub `concurrency` group because the sandbox is shared. Target ≤ 15 min without Sys-L |
| **main → staging** | After the staging apply | Smoke; full Sys-L suite; Sys-S: T-FR-02, T-FR-27, T-STR-15, T-AUZ-05 |
| **Nightly** | 02:00 | Whole Sys-L suite including test clocks; Hypothesis (1,000 examples, seed logged); Schemathesis deep (500 examples, stateful) against staging; mutmut on payments; Terraform apply tests and drift plan; thin-event fixture drift check; `pip-audit`; sandbox janitor; short load run on staging (trend only); concurrency tests repeated 3× to find flakes |
| **Pre-release** | Each prod promotion; before cutover | Each promotion: Sys-S failure matrix on the staging org sandbox, T-MIG-05, T-NFR-04. **Before cutover** (and after any change to ADR-06 or ADR-13): everything, plus T-LOAD-01…07, T-NFR-02, a secret-rotation rehearsal, the destination disable and enable alarm test, and the account-isolation suite on staging |
| Quarterly | | T-NFR-05, the restore drill |

| Environment | Used by | Stripe | Notes |
|---|---|---|---|
| Developer machine | Unit, integration, personal Sys-L | Personal org sandbox + CLI, keys in a git-ignored `.env.local` | Never shared with CI |
| CI runner (+ Docker) | Unit, property, integration, contract, Sys-L | **CI org sandbox**: accounts `donations`, `membership`, `school`, plus one unregistered account for F-28 (also used for the ignore-list case); secrets `sabeel/ci/stripe/org-key-api`, `…/org-key-worker` (the real restricted shapes) and `…/org-key-harness` (the extra rights tests need, such as refunds; 00 ADR-14) | Read through GitHub OIDC from Secrets Manager in the staging account (01 §8.2). Not available to fork PRs |
| Dev stack (AWS, CR-3) | A developer's manual checks of AWS-only changes before merge; T-TF-05 apply tests | The developer's personal org sandbox; the stack's own org destination | On demand, one per developer, destroyed after 8 h; synthetic data only |
| Staging (AWS) | Sys-S, nightly Schemathesis, T-LOAD-05/06, game days | **Staging org sandbox**, the copy of the live org, with the real org destination pointing at the staging API | The only place R-9 is proved |
| Prod (AWS) | T-LOAD-01…04, T-NFR-02, read-only smoke | Live: **no test ever writes to Stripe**; the load test excludes the Stripe routes | Before cutover only; synthetic data deleted afterwards |
| Terraform | Unit tests on the runner; apply tests in the dev account with the `ci-dev` role (CR-3) | – | Throwaway prefix, destroyed at the end |

**Using several sandbox accounts:** each test builds its own database whose registry maps `donations`, `membership` and `school` to the CI accounts, so tests never share rows; objects are tagged with `run_id`; the janitor removes leftovers; destination or account changes (F-15, F-32) run only in the staging org sandbox.

## Alternatives rejected

| Alternative | Why not |
|---|---|
| LocalStack | ADR-03; moto in-process covers what the tests need |
| `stripe-mock` | Stateless and slow to follow thin events and v2 endpoints; the fault transport and the sandbox cover more |
| VCR-style recorded cassettes | They hide API-version drift, which is what ADR-06 b pins |
| `unittest.mock` on SDK objects | Cannot check headers, versions or retries; the transport can |
| Locust | Closed workload model understates tail latency; k6's arrival-rate executors fit NFR-4 |
| Pact | One consumer; the OpenAPI spec with oasdiff and Schemathesis is the contract |
| One shared sandbox for developers and CI | Collisions and unrelated rate limits |
| Testing against live Stripe | Moves money; ADR-06 keeps write paths out of automation |

## Risks

| ID | Risk | Mitigation |
|---|---|---|
| T-R1 | Embedded Checkout may not be automatable in test mode, or may be flaky [UNKNOWN] | PW only for T-STR-01, 05, F-39-style rows and two journeys; fallback: run them by hand before release and cover the handler side with `stripe trigger` fixtures |
| T-R2 | The shared CI sandbox hits rate limits or object limits (test clocks, customers) | Serialised jobs, janitor, one clock per test, deleted afterwards |
| T-R3 | Org sandboxes, org keys and thin events are recent (00 R-9); a test may expose an unsupported behaviour | Run T-PERM and T-STR in the staging org sandbox first; ADR-13 fallback |
| T-R4 | Python 3.14 support in mutmut, Schemathesis, Hypothesis, moto and Testcontainers | Verify in the scaffold PR (06 B-R4) |
| T-R5 | Tests parse the diagrams in 03, so a doc restructure breaks them | Intended, and the failure is loud; the parser lives in `oracles/` |
| T-R6 | A load test in prod touches the production account | Before cutover only, synthetic data, `NOTIFICATIONS_MODE=log`, no Stripe routes, explicit cleanup |
| T-R7 | Concurrency tests are flaky | 3× repetition nightly; a flaky test is quarantined for at most 7 days |
| T-R8 | Suite time and Actions minutes grow | Parallel units, template databases, path filters for Sys-L |

## Open Questions

| # | Question | Decides |
|---|---|---|
| OQ-T1 | (Verification item, not an owner question: Stripe org sandbox, phase 1.) Can an org sandbox hold restricted keys with the same permissions as the prod `api` and `worker` keys, and may they be stored as `sabeel/ci/stripe/org-key-api` and `…/org-key-worker` (00 ADR-14)? | T-PERM-01/02 |
| OQ-T2 | (Verification item, not an owner question: Stripe sandbox, phase 1.) Does Stripe allow automated browsers on embedded Checkout in test mode? | T-R1, how many Sys-L rows run unattended |
| OQ-T3 | (Verification item, not an owner question: Stripe org sandbox, phase 1.) Can the harness key disable the org destination and remove an account from the org sandbox by API? | T-STR-15, T-STR-32 |
| OQ-T4 | (Resolved 2026-12-05, 08 P2-15: yes; those routes have p99 < 3 s.) May the p99 < 1 s verdict exclude the Stripe-calling routes (02 OQ-5)? | T-LOAD-01 thresholds |
| OQ-T5 | (Resolved 2026-11-15) The non-Stripe transition diagrams are in 05 §6a | T-SM-07, T-MIG-02 |
| OQ-T6 | (Resolved 2026-12-05, 08 P2-47: in the prod deployment, before go-live.) Is a load test with synthetic data in the prod deployment acceptable before cutover? The alternative is a prod-sized staging instance for a day, which costs more | T-8, T-LOAD-* |
| OQ-T7 | (Resolved 2026-12-05, 08 P2-12: the shared admin mailbox and the portal dropdown.) Who receives the monthly alarm-delivery test (04 OQ-O1)? | T-NFR-12 |
| OQ-T8 | (Resolved 2026-12-05, 08 P2-49: also a read-only replay of real tuition data in the prod deployment, T-MIG-10.) Is 90 % line coverage on the legacy-parity discount code enough, or should R-5 (repricing 229 live subscriptions) get a dedicated replay of real tuition data inside the prod deployment? | T-FR-19 |

## Requests to other docs

Status after the 2026-11-15 review ([10-review-log.md](10-review-log.md)).

| Doc | Request | Status |
|---|---|---|
| 00-decisions | **ADR-09:** add `nightly.yml` and `pre-release.yml` and the Sys-L `concurrency` group. **ADR-03:** the Playwright browsers install on the runner, not in a registry image | Accepted in 00 CR-2 |
| 01-architecture | CI secrets `org-key-api-ci`, `org-key-worker-ci`, `org-key-ci` and a `ci-test` OIDC role; a prod load-test window before cutover; alarm names kept stable (T-NFR-12 reads them) | Done in 01 §8.1 – §8.2 (names `sabeel/ci/stripe/org-key-{api,worker,harness}`); 01 §9 now points to 04 §2.4 as the one alarm list; the load-test window is in the 09-plan build order |
| 02-api | Keep `x-permission` on every route and the 02 §2 table in one parseable shape; the 11 public routes (two guest checkout routes added by 08 P2-14) are a fixed list (T-AUZ-05) | Kept: the new admin routes are not public, so the list stays at 11 (CR-3 G-3) |
| 03-stripe | T-STR ids stay stable; the state diagrams in §4 keep the Mermaid `A --> B` form (T-SM-01); tell tests if an `Op` is added | Kept; `cs_expire` and `seti_cancel` were added to the `Op` list (T-ARC-02 picks them up) |
| 04-notifications-observability | Alarm names and thresholds are the oracle for T-NFR-12; metric names for T-STR rows | Kept; 03 §13 now names the 04 alarms per failure |
| 05-data-model | Transition diagrams (Mermaid `A --> B`) for the non-Stripe aggregates; the constraint list in one parseable place (T-MIG-02 can read the DBML); role grants | Done in 05 §6a, the DBML and §7 |
| 06-backend-structure | `FakeStripeTransport` plugs into the gateway's `http_client`; `oracles/` and `tests/` layout as in §2; the architecture tests in T-ARC | Already in 06 §2.4, §1 |
| Migration | T-MIG-05 and the secret scan reused in the cutover rehearsals; the rehearsal on a prod copy runs T-NFR-08 | Open: no Migration doc yet; carried in the 10-review-log hand-off register |
| Security | PII and PAN canary corpus; T-AUZ and T-TEN as the evidence for the access-control review | Carried in 09-plan (no Security doc yet) |
| Cost | Actions minutes, staging org sandbox, one prod load-test window | 08 lists CI minutes outside the AWS total; sandboxes have no Stripe charge |
| Front end (R-3) | The portal can run Schemathesis or `oasdiff` against `openapi.json` in its own pipeline | Other repo; carried in the 10-review-log hand-off register |

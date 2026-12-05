# 10 – Consistency review log (2026-11-15, CR-2)

Lead-architect pass over `docs/proposed/` 00 – 08: every "Requests to other docs" item is resolved, and every naming or behaviour conflict between docs is settled. Everything is **[PROPOSED]**. The binding outcome is in [00-decisions.md](00-decisions.md) (CR-2 line, the accepted ADR text, "Canonical names"). Each doc's "Requests to other docs" table now has a **Status** column. The combined plan is [09-plan.md](09-plan.md).

## 1. Decisions

| # | Decision [PROPOSED] | Rationale (1 line) |
|---|---|---|
| RV-1 | 00 gains a binding "Canonical names" table (queues, topics, schedules, secrets, Stripe-facing routes) | Five docs had invented their own names; one registry stops the drift |
| RV-2 | A request that 00 can absorb without changing a decision's intent is accepted into the ADR text, not kept as a deviation | The ADRs stay the single source; downstream docs stop carrying exceptions |
| RV-3 | Where two docs disagree, the doc that owns the topic wins: 02 owns route names, 03 owns Stripe behaviour, 04 owns alarms and thresholds, 05 owns the schema | Ownership is unambiguous and matches each doc's scope |
| RV-4 | Requests addressed to docs that do not exist yet (Security, Migration, runbooks, front end) go to the §3 hand-off register | They need an owner, not a guess |

## 2. Changes and why

| # | Inconsistency found | Resolution | Why | Files changed |
|---|---|---|---|---|
| C-01 | **Queues.** 01: 3 standard queues incl. `tasks`. 03: FIFO `stripe-events`, `outbox`. 04: adds `notifications`, `ses-events`. 05: no `task` table, `outbox.group_key` for FIFO. 06 OQ-B1 asked which | 4 queues: FIFO `stripe-events.fifo`, `outbox.fifo`; standard `notifications`, `ses-events`; each with a same-type DLQ; plus `scheduler-dlq`. Placement and account verification are outbox `domain` ops. ESM concurrency 3 + 3 + 2 + 2 = 10 | Per-object order for money (03 D-6); the schema already modelled it (05); emails get their own DLQ and severity (04) | 00 ADR-04, names; 01 A-1, §2, §4, §5.2 – 5.5, §6, §7, §8.1, §11; 03 §6, §8; 04 §2.3; 06 §1, §3, §4; 07 T-FR-25; 08 SQS row; `img/01-container.drawio` labels |
| C-02 | **SNS topics.** 01: `ops-alarms`; 04: `ops-critical`, `ops-warning` and the `ses-events` adapter; 01 A-14 said "no bounce consumer" | 04's three topics; A-14 now routes SES events to the `ses-events` consumer | Severity routing (04 O-5); suppression list must stay true (MON-5) | 00 ADR-04; 01 A-14, §2, §4, §6, §7, §8.1, §8.3, §11 |
| C-03 | **Schedules.** Reconciliation 03:00 (01) vs 03:30 (03); the synthetic check (04), card-expiry flags (03 F-04), retention purges (05 §7) and poll open/close (legacy PollScheduler, 05 indexes) had no schedule | 7 schedules; reconciliation 03:30; new daily `housekeeping` (04:30) for purges, polls and card expiry | 03 owns reconciliation; every job needs a trigger and a dead-man alarm | 00 names; 01 §4; 04 `JobCompleted`, `job-missed ×4`; 05 §7; 06 §1, §3, OQ-B2 |
| C-04 | **Stripe-facing routes.** 03 used `/v1/payments`, `/v1/payment-methods/setup`, `/v1/billing-portal`; 01 diagrams used legacy paths; 02 had no SetupIntent for scheduled donations (03 U-3), no publishable-key probe, no on-demand reconcile | 02 names are canonical. Added `POST /v1/setup-intents`, `…/stripe-accounts/{id}/probe`, `…/confirm-probe`, `…/reconcile`. `GET /v1/checkout-sessions/{id}` is the one status poll, and checkout ids are attempt ids | 02 owns the contract (RV-3); 03's flows needed routes to exist | 02 §3.1, §4, §5, API-R2; 03 D-8, §7, §11.1, §11.7; 01 §5.2, 5.3, 5.5; 07 T-LOAD-05 |
| C-05 | **Deactivation.** 02: async 202 in the worker. 03: `api` expires sessions, worker lists subscriptions. ADR-06 e: worker lists. The worker key has no Checkout write | Synchronous in `api`: counts live subscriptions in the local mirror, 409 `open_subscriptions` without acknowledgement; one transaction pauses rows and cancels attempts; `api` expires sessions; the outbox cancels PaymentIntents. Clean-up ops are allowed on `deactivated` refs | Keeps ADR-06 (a) key split; 02 explicitly asked 03 to decide | 00 ADR-06 (c), (e); 02 §3.1; 03 §3.1, §3.4, §11.7 |
| C-06 | **Account activation.** ADR-06 e and 01 §5.5 activated after `GET /v1/account` alone; 03 §3.4 also required the publishable-key probe | Both are required: `verified_at` and new `pk_verified_at`, enforced by `ck_stripe_account_active_verified` | A wrong `pk_` breaks every checkout for a school | 00 ADR-06 (e), ADR-07 (b); 01 §5.5; 05 DBML |
| C-07 | **Emails.** 03 §8 sent emails and staff alerts as outbox kinds `email`, `notify_staff`; 04 N-1 and 05 `ck_outbox_kind` make them `notification` rows | `notification` rows; the outbox holds only `stripe_call` and `domain` | 05 owns the schema; one email path with one DLQ | 03 D-7, §8, §10, §11.1, §11.2, §11.4 |
| C-08 | **Staff alerts with no recipient.** 03's failure matrix alerts staff (disputes, early fraud warnings, refund failures, `needs_review`, tuition overdue); 04 had no template and 05 no recipient topic for them | 04 catalogue rows 13 – 24; topic `payment_alerts`; org-level lists (`notification_recipient.school_id` NULL) for the donations and membership accounts | Every alert needs a template and a recipient | 04 N-6, §1.3; 05 DBML, §1; 02 §3.1, §3.3 |
| C-09 | **Alarm thresholds in three places.** 01 §9 vs 04 (connections > 50 vs > 70; memory 200 vs 150 MB); 03 §13 had its own (F-37 > 5 vs 04 ≥ 10) | 04 §2.4 is the single list; 01 §9 points to it; 03's "Alert?" column names the 04 alarm; connections > 50 (cap 54). Added `outbox-dead`, `stripe-api-errors`, `stripe-cross-account`, `nat-anomaly`, CPU credit balance, DLQ alarms for `ses-events` and `scheduler-dlq`, and a Budgets row | 04 owns alarms (RV-3); 03 and 08 asked for these alarms | 01 §9; 03 §13; 04 §2.3, §2.4 |
| C-10 | **Health route.** 02: liveness without DB. 04: synthetic check expects a DB hop, asks for shallow + deep | One public `GET /v1/health` with a 500 ms DB ping | Keeps the fixed list of 9 public routes (07 T-AUZ-05) | 02 §3.1; 04 Requests |
| C-11 | **Permissions.** 04 used `notifications.manage` for staff lists while 02 used `school.setup`; `audit.read` and the admin notification routes were missing from 02 | School lists stay under `school.setup`; new `notifications.manage@O` (failed list, resend, org-level lists) and `audit.read@O` (`/admin/audit-events`) | School settings belong to school admins; org lists and audit to org admins | 02 §2, §3.1; 04 N-6 |
| C-12 | **Retention and tracing.** Access logs 90 d (01) vs 30 d (04); X-Ray on `api`, `worker` (01) vs also `jobs` (04); CloudTrail 1 year (01) vs 400 days (04) | Access logs 90 d; tracing on 3 functions; CloudTrail 400 days | Longest investigation window wins at negligible cost; 04 owns tracing | 01 A-17, §7; 04 O-1 |
| C-13 | **Request id.** 02 C-18: API Gateway id only; 04 O-2 and 06: client UUID, else the gateway id | 04's rule, stored as `correlation_id`, returned as `request_id` | Client correlation across retries | 02 C-18 |
| C-14 | **Profile creation.** 02 §4 said `POST /v1/users` is replaced by a PostConfirmation trigger; 01 A-4 rejected that trigger (JIT on first call) | JIT on first authenticated call | 01 owns the trigger set; the trigger would need VPC and DB access | 02 §4 |
| C-15 | **CI secrets.** 01: one `org-key-ci`; 06/07: three keys with other names; no `ci-test` role in the IAM table | `sabeel/ci/stripe/org-key-{api,worker,harness}`; `ci-test` role in 01 §8.1 | Real key shapes in CI (T-PERM) plus a harness key | 00 ADR-14; 01 §8.1, §8.2; 07 §5, OQ-T1 |
| C-16 | **IAM gaps.** Receipts are PDFs in S3 `private` (02 download URL, 05 `tax_receipt_pdf`), but 01 denied the worker any `private` access; `api` could presign only `aid-docs/` although homework and student photos are private (05 `ck_media_private`) | Prefixes `aid-docs/`, `homework/`, `student-photos/`, `tax-receipts/`; worker writes receipts; CMK key policy adds `worker` and `ses.amazonaws.com` | Least privilege that still lets the flows work | 01 §7, §8.1, §8.3 |
| C-17 | **Worker batch and retries.** 03: batch 10; 01: batch 5. 03: `dead` after 8 attempts and 1 h / 23 h backoffs vs SQS `maxReceiveCount` 5 | Batch 5. Short retries use SQS redelivery; long backoffs use `next_attempt_at` plus the sweeper; `dead` after 8 → `outbox-dead` alarm | 01 owns the ESM config; both retry styles are needed | 01 §4; 03 §6, §8 |
| C-18 | **Schema references.** 03 kept a superseded DBML fragment (polymorphic subject, `uq_live_attempt`, 4 outbox kinds); 07 oracles pointed at it; 03 F-02 and 07 T-STR-02 used book fee `due` (not in the enum) | Fragment removed (05 is the only schema); `payment_failed`; `uq_attempt_live_*`; oracles → 05 | Two schemas cannot both be truth | 03 F-02, F-16, STR-25, Requests; 07 T-4, `oracles/`, T-STR-02, T-CON-03, T-SM-06, T-MIG-02 |
| C-19 | **Missing oracles.** 07 OQ-T5 and 06 asked for non-Stripe transition tables; 05 had only enums | 05 §6a: 10 Mermaid state diagrams | T-SM-07/08 need an independent oracle | 05 §6a; 07 T-SM-07, OQ-T5 |
| C-20 | **Idempotency takeover and ids.** 06 §2.3 needed a 2-minute takeover for inline Stripe commands and app-supplied ids; 02 C-9 did not cover inline commands | `idempotency_key.in_flight_until` + `ck_idempotency_lease`; 05 D-2 and DBML header; 02 C-9 and C-10 | Same 409 semantics for every command | 05 DBML, D-2; 02 C-9, C-10 |
| C-21 | **Counts and ids.** 07 T-TEN-04 said 6 composite-FK tables (05 §3 has 8); T-ARC-06 sat before T-ARC-04; the 07 §5 "Pre-release" row was missing its "When" cell; 06 and 07 headers said `05-data-model.md` was missing; 02 Requests addressed "04-data-model" | Corrected | Test oracles must match the schema | 07; 06; 02 |
| C-22 | **Cost figures.** 00 R-2 ≈ $141 vs 08 $168.91; ADR-01 NAT $36.50 without IPv4; ADR-14 $1.20; 01 AR-7 $0.045/GB; 04 "$19 of headroom". C-01, C-09 and C-15 also changed the bill | 08 re-priced (FIFO $0.50/M and standard $0.40/M from the Price List, ca-central-1): prod + staging **$173.09** at 1× (≈ $163 with free tiers); figures propagated | 08 owns cost (RV-3) | 08 §1 – §5; 00 R-2, ADR-01, ADR-14, summary; 01 AR-7; 04 §2.1, R-O1 |
| C-23 | **Requests to 00 accepted** (RV-2): ADR-01 `migrate`; ADR-02 import-linter, pydantic-settings, `uuid7`, Logger + Metrics, tracing; ADR-03 moto profile, Playwright on the runner; ADR-04 FIFO and the SES adapter; ADR-05 CMK and ca-west-1 backups; ADR-06 (a) Radar read, (c) `pending` and `deactivated` exceptions, (e) key mode + `pk_`, (f) per-key metrics + log query; ADR-07 (b) `unreachable`; ADR-09 workflows; ADR-13 22 types, fetch the related object only; ADR-14 RDS master and CI secrets | Accepted into the ADR text and the decisions summary | No intent changed | 00 |
| C-24 | **Resolved questions.** 04 OQ-O4 (dunning emails) is answered by 03 D-10; 06 OQ-B1/B2 by C-01/C-03; 07 OQ-T5 by C-19; 01 AR-6 closed by C-23 | Marked resolved; new 05 OQ-D14 (membership `withdrawn`, `pending_review` have no route) | Open lists must be really open | 01, 04, 05, 06, 07 |

## 3. Hand-off register

Requests whose owning doc does not exist yet. The next documents must cover them.

| Future doc | Items | From |
|---|---|---|
| Security | IAM Identity Center permission sets and break-glass; checkov skip list review; CMK key-policy review; staff TOTP enforcement when `api` has no Cognito admin rights; secret resource policies; Stripe access policies on org keys (00 OQ-6); org Dashboard roles and 2FA; org-key compromise runbook; scoped RBAC review (ADR-07 layer 2); DMARC rollout; PII and PAN canary corpus; `app_user` anonymisation procedure; 404-vs-403 rule; env-value guard, gitleaks, banned-API rules | 00, 01, 02, 04, 05, 06, 07 |
| Migration | ADR-12 runbook including the ADR-06 (e) steps; ETL per 05 §9 with the 05 §7 gates; resolve 05 OQ-D1, D2, D4 – D7, D9, D10 before the first rehearsal; post-ETL secret-pattern scan (shared `scan_secret_patterns.py`); mirrors rebuilt from Stripe; T-MIG-05 and T-NFR-08 in rehearsals; Cognito migrate-user cross-account role (01 OQ-A7); `NOTIFICATIONS_MODE=log`; SES production access and DNS before cutover; keep the us-east-1 SES identity 30 days; delete legacy VPC endpoints right after cutover (08 CR-9); remove legacy files (06 OQ-B4); resolve 00 OQ-8 first | 00, 01, 03, 04, 05, 06, 07, 08 |
| Ops runbooks | NAT AZ switch, DLQ redrive, alias rollback, PITR restore, cross-Region restore drill (04 §2.4 holds the per-alarm runbook lines) | 01 |
| Front end (other repo, R-3) | 02 §5 table: access tokens, new domain, problem+json and the gateway `{message}` shape, cursors, `Idempotency-Key`, `If-Match`, 202 polling, `publishable_key` from responses, poll `GET /v1/checkout-sessions/{id}` after redirects, `upload_id`; run `oasdiff` or Schemathesis against `openapi.json` | 00, 01, 02, 07 |

## 4. Validation (2026-11-15)

| Check | Command | Result |
|---|---|---|
| Mermaid | Every ```` ```mermaid ```` block in `docs/proposed/*.md` and `draft/00-sketch.md` extracted and rendered with `npx -y @mermaid-js/mermaid-cli -i <file> -o <file>.svg` | 39 render, 0 failures: 36 in the numbered docs (01: 9, 03: 14, 04: 1, 05: 10, 06: 1, 09: 1) and 3 in the draft |
| DBML | `npx -y -p @dbml/cli dbml2sql docs/proposed/05-data-model.dbml --postgres` | Parses: 58 tables, 143 FKs |
| DBML in Postgres | Generated SQL loaded into a throwaway local `postgres:18` container (127.0.0.1, removed afterwards) | Loads; 58 tables, 143 FKs, 102 CHECK constraints |
| Traceability | Script: every Critical/High ID in `docs/current/*.md` appears in 09 §11; FR-1 … FR-16 appear | 51 / 51 issues, 16 / 16 FRs |
| Test ids | Script: 03 §13 T-STR ids vs 07 §4.3; T-ids cited in 00 – 08 vs 07 | 39 = 39; no undefined or duplicate id |
| 09 length | Rendered to PDF (Letter, 10.5 pt, 0.7 in margins) | 4 pages |
| Stale names | `grep` for `tasks` queue, `ops-alarms`, `/v1/payments`, `uq_live_attempt`, `org-key-ci`, `03:00`, `connections > 70`, `Batch 10`, `SendRawEmail` | Only inside the quoted original requests in "Status" tables |

## Alternatives rejected

| Alternative | Reason (1 line) |
|---|---|
| Keep 01's three standard queues and drop FIFO | Loses per-object order that 03 and the 05 schema rely on |
| Keep a `tasks` queue next to `notifications` | Placement and verification fit the outbox; a fifth queue adds a DLQ with no new guarantee |
| Adopt 03's `/v1/payments` resource | Collides with 02's Checkout Session resources and C-1 naming; 02 owns the contract |
| Two health routes (shallow and deep) | Would make 10 public routes and break the fixed list |
| Keep the 03 DBML fragment "for reference" | Two schemas drift; 05 already records the differences |

## Risks

| ID | Risk | Mitigation |
|---|---|---|
| RV-R1 | Synchronous deactivation trusts the local subscription mirror, which can lag Stripe by up to 24 h | Reconciliation R-3 daily; `rejected_deactivated` alerts if a payment lands later (03 F-29) |
| RV-R2 | The publishable-key probe adds a manual step before a school can take payments | It runs in the same admin screen as registration; failure keeps the row `pending` with `pk_mismatch` |
| RV-R3 | FIFO groups can block one object behind a poison message until the DLQ (03 R-S4) | Per-group blocking only; `dlq-money` Sev1 |

## Open Questions

| # | Question | Decides |
|---|---|---|
| OQ-RV1 | Owner: confirm the no-Connect question (00 OQ-5). Every Stripe change above assumes organization keys and `Stripe-Context` are allowed | ADR-06, ADR-07, ADR-13 |
| OQ-RV2 | Owner: is the ≈ $13/mo overrun of the $160 ceiling accepted, or should 08 §4 savings be taken now (08 OQ 2)? | 08, 00 R-2 |
| OQ-RV3 | Should the membership application get a `withdraw` route (05 OQ-D14)? | 02 §3.7, 05 §6a |

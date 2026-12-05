# 04 – Notifications and observability (target system)

Binding input: [00-decisions.md](00-decisions.md). Evidence: [05](../current/05-metrics-notifications.md), [07](../current/07-requirements.md), [08](../current/08-answers.md). Prices: AWS Price List API, ca-central-1, 2026-11-14; us-east-1 since 08 P2-23 (metric and alarm prices are the same there; logs are $0.50/GB, 08 §1). AWS facts checked in the AWS docs on 2026-11-14 are marked *(docs)*. All **[PROPOSED]**.

## 1. Notifications

### 1.1 Architecture

```mermaid
flowchart LR
  subgraph TX["api or worker, one DB transaction"]
    chg["domain change<br/>status-guarded update"] --> nrow[("notification row<br/>dedupe_key UNIQUE")]
  end
  nrow -->|"notification_id via SQS SendMessage after commit"| qn["SQS notifications"]
  sweep["jobs sweep, every 5 min"] -.->|"queued rows older than 2 min via SQS SendMessage"| qn
  qn -.->|"5 failed receives"| dlqn["DLQ notifications"]
  qn --> wn["worker: notifier handler"]
  wn -->|"claim row, render template"| nrow
  wn -->|"SendEmail + tags notification_id, template via SESv2"| ses["SES config set sabeel"]
  cog["Cognito emails"] -->|"verify, reset, invite via SES"| ses
  ses -->|"delivered mail"| rcpt["recipient"]
  ses -->|"bounce, complaint, reject events"| sns["SNS ses-events adapter"]
  sns --> qs["SQS ses-events"]
  qs -.->|"5 failed receives"| dlqs["DLQ ses-events"]
  qs --> ws["worker: ses-event handler"]
  ws -->|"set status, add email_suppression"| nrow
  ws -->|"EMF NotificationOutcome"| cw["CloudWatch"]
  wn -->|"EMF NotificationOutcome"| cw
```

No bus: one consumer (ADR-04). No new Lambda: both handlers live in `worker` (ADR-01).

### 1.2 Decisions

| # | Decision [PROPOSED] | Rationale / addresses |
|---|---|---|
| N-1 | A `notification` row is inserted in the **same transaction** as the domain change. `dedupe_key = template:entity:entity_id:entity_version` is UNIQUE, so a retried request creates nothing new. | ADR-11 outbox pattern; MON-4 (today a failed send is lost) |
| N-2 | After commit the caller sends `notification_id` to SQS `notifications`. `jobs` re-enqueues rows still `queued` after 2 min. DLQ after 5 receives; visibility timeout 6 × function timeout; partial-batch responses. | ADR-04; MON-4 |
| N-3 | The notifier claims the row with a status-guarded `UPDATE`, renders, calls SESv2 `SendEmail` with config set `sabeel` and tags `notification_id` + `template`, then stores `ses_message_id`. SES has no idempotency token, so a crash between send and commit can duplicate one email (R-O2). | ADR-11; NFR-23 |
| N-4 | Transient errors (throttle, 5xx, timeout) raise and retry. Permanent ones (`MessageRejected`, render error, address suppressed) set `failed` or `suppressed`, are not retried, emit a metric and appear in an admin list. DLQ messages are redriven after the fix. | MON-4 |
| N-5 | Templates are Jinja2 files in the repo (`app/notifications/templates/<key>/<version>/<locale>/{subject,text,html}`), rendered in the app. The row stores `template`, `template_version` and `locale`. **Languages (08 P2-37):** every customer template has `en` and `ar`; staff and alarm templates are `en` only. The locale comes from `app_user.email_locale` (default `en`) or, for a guest donor, `payment_attempt.guest_locale` (NULL → `en`), and is copied onto the row at insert, so a resend uses the same language. Arabic HTML sets `lang="ar" dir="rtl"`; dates and amounts are formatted per locale (Babel). CI snapshot-tests every template in each locale and fails if a customer template lacks one. The receipt PDF is rendered from the receipt row at send time and attached, so a resend is identical; it is English only (08 P2-38). Arabic text: a machine-translated draft, checked by a staff reviewer before release (08 P2-39). | Testing constraint; FR-6; 05 §3 (0 SES templates today); 08 P2-37 |
| N-6 | Every message is transactional, so there is no per-user opt-out or unsubscribe link (CASL, 08 P2-36). Marketing email is planned for later and out of scope; it would bring consent records and its own configuration set. Staff recipients are `notification_recipient` rows by topic (`application_submitted`, `tuition_payment_alerts`, `payment_alerts`; FR-13, replaces the 2 hard-coded addresses). The school's lists (`application_submitted`, `tuition_payment_alerts`) are edited through `PATCH /v1/school/settings` (`school.setup`); `payment_alerts` (donations and membership accounts) through `PUT /v1/admin/notification-recipients/{topic}` (`notifications.manage`, 02 §3.1). One school, so no list has a school scope (08 P2-7). | FR-13, Q-24 |
| N-7 | **Bounces and complaints:** the config set publishes bounce, complaint and reject events to SNS `ses-events` → SQS (+DLQ) → `worker`. The handler matches on the `notification_id` tag, updates the row, upserts `email_suppression` (hard bounce, complaint; soft bounces are only counted) and emits metrics. SES account-level suppression for bounces and complaints is pinned in Terraform *(docs: on by default for accounts created after 2019-11-25)*. Mail to a suppressed address is accepted but not sent *(docs)*, so the notifier also checks `email_suppression` first. Cognito uses the same config set. SNS is only an adapter because SES cannot publish to SQS (Requests). | MON-5; FR-1 |
| N-8 | **Identity:** the existing domain identity `sabeelcenter.ca` in the account is reused (08 P2-25): verified, Easy DKIM on, production access on at 50,000/day, account suppression list for bounces and complaints [CONFIRMED 2026-12-05, `sesv2 GetAccount`, `GetEmailIdentity`]; no custom MAIL FROM today, so add one: custom MAIL FROM `mail.sabeelcenter.ca` with MX and SPF TXT; DMARC `p=none` with an `rua` mailbox, raised to `quarantine` after 30 clean days (R-O7). Staging uses `stg.sabeelcenter.ca` in the same account. Staging and prod share the account suppression list and sending quota, so staging sends only to test mailboxes, and its configuration set `sabeel-staging` overrides the account suppression list [INFERRED from SES configuration-set suppression options; verify in staging]. From `Sabeel <no-reply@…>`, Reply-To a monitored mailbox. | MON-5; R-4 |
| N-9 | **Sandbox:** prod requests production access (`PutAccountDetails`, TRANSACTIONAL) before cutover; Cognito also needs it *(docs)*. Staging stays in the sandbox on purpose: it can only mail verified addresses, and tests use the SES mailbox simulator. | R-4 (00) |
| N-10 | Env `NOTIFICATIONS_MODE = off \| log \| live`. ETL rehearsals on the prod copy (ADR-12) and Stripe event replay run `log`; cutover flips to `live`. | R-O3 |

### 1.3 Notification catalogue

Covers every row of 05 §3 (Phase 1). 08 drops none. Rows 1–10 and 13–24 are `notification` rows sent through the notifier; all use From `no-reply@`. Rows 13–24 come from the 03 failure matrix (CR-2). "Payment alerts list" = `tuition_payment_alerts` for the school account, or `payment_alerts` for the donations and membership accounts (N-6).

| # | Event | Channel | Recipient | Template | Trigger source | Timing | FR ID |
|---|---|---|---|---|---|---|---|
| 1 | Application submitted | Email | Parent | `application.submitted.parent` | `api` submit, same tx | ≤ 1 min after commit | FR-2 |
| 2 | Application submitted | Email | School staff list (`application_submitted`, configurable) | `application.submitted.staff` | `api` submit, same tx | ≤ 1 min | FR-13, FR-5 |
| 3 | Application approved | Email | Parent | `application.approved` | `api` approve, same tx | ≤ 1 min | FR-5 |
| 4 | Application rejected | Email | Parent | `application.rejected` | `api` reject, same tx | ≤ 1 min | FR-5 |
| 5 | Financial aid approved (discount %) | Email | Parent | `aid.approved` | `api` aid decision, same tx | ≤ 1 min | FR-5, FR-10 |
| 6 | Cancellation request approved | Email | Parent | `cancellation.approved` | `api` approve, same tx | ≤ 1 min | FR-5, FR-3 |
| 7 | Admin cancels a subscription | Email | Parent | `subscription.cancelled_by_admin` | `api` admin cancel, same tx | ≤ 1 min | FR-5 |
| 8 | Membership application created or status changed | Email | Applicant | `membership.application_status` | `api` status change, same tx (replaces the DynamoDB stream) | ≤ 1 min | FR-7, FR-9 |
| 9 | Scheduled donation payment failed | Email | Donor | `donation.scheduled_failed` | `worker`, when the outbox charge result is a failure | ≤ 5 min after the attempt | FR-6, FR-8 |
| 10 | Tax receipt issued | Email + PDF | Donor (app-created donations only, Q-3); a guest at the checkout email (08 P2-14) | `tax_receipt.issued` | `worker`, same tx that issues the receipt number | ≤ 5 min after payment success | FR-6 |
| 11 | Sign-up verify, password reset, staff invite | Email via Cognito → SES | End user, staff | Cognito message templates (Terraform), each one message in English then Arabic (08 P2-37: Cognito keeps one template per pool, and a new user has no saved language) | Cognito | Immediate | FR-1 |
| 12 | Portal support email | SMTP from the portal's own `/api/support` route (other repo; nodemailer; host from the portal's `SMTP_HOST` setting [UNKNOWN which host]) | The portal's configured support address; Reply-To the user | Portal-owned | Portal | Unchanged | R-3 (00); OQ-O6 (resolved by evidence) |
| 13 | **New:** subscription renewal payment failed (once per invoice × attempt) | Email | Payer (parent, donor, member) | `payment.failed_renewal` | `worker` on `invoice.payment_failed` | ≤ 5 min after the event | FR-3, FR-6; STR-16 (03 D-10, F-23) |
| 14 | **New:** payment needs authentication (off-session 3DS, first or renewal invoice) | Email with the pay-now or hosted invoice link | Payer | `payment.action_required` | `worker` on `payment_intent.requires_action`, `invoice.payment_action_required` | ≤ 5 min | FR-3, FR-6; STR-17 (F-06) |
| 15 | **New:** off-session book-fee charge failed | Email with the pay-now link | Parent | `book_fee.payment_failed` | `worker`, outbox charge result | ≤ 5 min | FR-3, FR-5; STR-16 (F-02, F-03, F-07) |
| 16 | **New:** delayed payment method failed | Email | Payer | `payment.async_failed` | `worker` on `checkout.session.async_payment_failed` | ≤ 5 min | FR-6 |
| 17 | **New:** saved card expires within 90 days | Email with an update-card link | Parent or donor | `card.expiring` | `housekeeping` job | Daily | FR-2, FR-6 (F-04) |
| 18 | **New:** refund confirmation | Email | Payer | `payment.refunded` | `worker` on `charge.refunded` | ≤ 5 min | FR-6; STR-21 (F-17, F-18) |
| 19 | **New:** membership suspended or ended | Email | Member | `membership.ended` | `worker` on subscription `canceled` (the programs account cancels after retries, 08 P2-33) or `unpaid` | ≤ 5 min | FR-9 (F-24, F-25) |
| 20 | **New:** tuition overdue, or tuition subscription ended | Email | Parent + payment alerts list | `tuition.overdue` | `worker` on subscription `unpaid` (the schools account marks unpaid, 08 P2-32; an admin decides), `canceled`, `incomplete_expired` | ≤ 5 min | FR-3, FR-5 (F-06, F-24, F-25) |
| 21 | **New:** dispute opened, won or lost | Email with the evidence due date | Payment alerts list | `staff.dispute` | `worker` on `charge.dispute.*` | ≤ 5 min | STR-21 (F-20 – F-22) |
| 22 | **New:** early fraud warning | Email | Payment alerts list | `staff.fraud_warning` | `worker` on `radar.early_fraud_warning.created` | ≤ 5 min | STR-21 |
| 23 | **New:** refund failed, effects reversed | Email | Payment alerts list | `staff.refund_failed` | `worker` on `refund.updated` (`failed`) | ≤ 5 min | STR-21 (F-19) |
| 24 | **New:** payment needs review (amount or currency mismatch, second payment for one subject) | Email | Payment alerts list | `staff.payment_needs_review` | `worker` handler or `reconciliation` | ≤ 5 min / daily | F-26, F-38 |

Not carried over: SNS SMS (no code; MON-13), push, Slack and webhooks (none existed), Stripe-sent customer emails (kept off, Q-5). The Stripe webhook in 05 §3 is inbound and lives in ADR-13.

## 2. Observability

### 2.1 Decisions

| # | Decision [PROPOSED] | Rationale / addresses |
|---|---|---|
| O-1 | **Logs:** Powertools Logger, JSON, INFO. No `log_event` (ADR-02). Fields and PII rules in §2.2. Retention 30 d prod / 14 d staging; HTTP API access logs (JSON, 90 d, 01 A-17) on; the Terraform module sets retention on every log group. | MON-6, MON-8, NFR-21, NFR-22 |
| O-2 | **Correlation:** `correlation_id` is the client `X-Request-Id` if it is a UUID, else the API Gateway request id. It is returned in a response header and in error bodies, copied to every outbox, notification and `stripe_event` row and SQS attribute, and reused by `worker`. `jobs` creates one per run. | NFR-12; STR-8 forensics |
| O-3 | **Tracing:** Lambda active tracing on `api`, `worker`, `jobs`; trace id in every log line (`xray_trace_id`). HTTP API has no X-Ray support *(docs)*, so a trace starts at Lambda. The default X-Ray rule (1/s + 5 %) samples about everything at 0.1 RPS average and 1.06 RPS peak hour (NFR-4) and about 1/s + 5 % in bursts. No ADOT layer or X-Ray SDK at launch. Sampling: the default rule at launch; switch to a fixed rule (1/s reservoir + 5 %) if traces exceed 100k a month (08 §4). | MON-7, NFR-5/6/26 |
| O-4 | **Metrics:** Powertools Metrics (EMF), namespace `Sabeel`. No `env` dimension, since the environment is the AWS account (ADR-09). Business metrics are in §2.3; high-cardinality cuts (per route, per Stripe account × operation) are Logs Insights queries over structured log lines, not metrics. | NFR-19; cost (below) |
| O-5 | **Alarms:** Terraform, two SNS topics `ops-critical` and `ops-warning` (ADR-04). Every alarm sets `alarm_actions` and `ok_actions` (the dropdown shows recovery, O-9) and `treat_missing_data` explicitly, uses M-of-N and p99 (never average), and has a minimum-volume guard on rates. Topics use a customer-managed KMS key that trusts `cloudwatch.amazonaws.com`, or none; the AWS-managed key breaks alarm delivery *(docs)*. | MON-1, NFR-19 |
| O-6 | **Synthetic check:** Scheduler → `jobs` every 5 min calls `GET /v1/health` on the public domain (DNS, TLS, API Gateway, `api`, DB ping) and emits `SyntheticOk`. Q-25 says nothing watches the system today. | NFR-26, MON-1 |
| O-7 | **Audit:** an append-only `audit_event` table written in the same transaction as the action (§2.5), plus one CloudTrail trail for the account (08 P2-25). | NFR-24, ADR-14 |
| O-8 | **Dashboards:** two, as code (§2.6), plus saved Logs Insights queries. | MON-1 |
| O-9 | **Alerts in the portal (08 P2-12 [OWNER-CONFIRMED]: every admin sees all alarms in the notifications dropdown, email as backup).** Both SNS topics deliver to SQS `ops-alerts` (+DLQ) → `worker`, which stores one `ops_alert` row per SNS message: CloudWatch state changes (ALARM and OK), RDS events and Budgets alerts. It deduplicates on the SNS message id and takes the severity from the topic. `GET /v1/admin/alerts` (02 §3.1) serves the dropdown to every role with `ops_alerts.read` (Admin and SchoolAdmin by default) and adds the runbook line of §2.4 from a code catalogue keyed by alarm name. **Email backup:** only `ops-critical` has an email subscription, to one shared admin address (01 §10, never written in docs); `ops-warning` is dropdown-only. No SMS. Rows are kept 90 days (05 §7). The `ops-alerts` DLQ alarm is Sev1, so a broken feed still emails. | MON-1, NFR-19, R-O5 |

Cost, prod (one school, 08 P2-7): about 46 custom series × $0.30 = **$13.80**; about 40 alarm metrics × $0.10 = **$4.00**; about 1 GB of logs × $0.50 = **$0.50** plus storage at $0.03/GB-month (us-east-1, 08 P2-23); SES at $0.0001 per recipient (466 sends a month, about $0.05). Log volume is [INFERRED] from 260k requests a month at about 1.5 KB; the as-is 7.4 GB was mostly `log_event` dumps (08 R-6). Dashboard, X-Ray, Logs Insights and CloudTrail data-event prices were not retrieved. Total ≈ $17.60 a month, priced in 08 §1. Staging emits the same series from the same code but only for the hours it is active (≈ 30 % of the prod cost, 08 §1). The design is already above the $160 ceiling (00 R-2), so R-O1 lists what to drop first.

### 2.2 Log fields and PII rules

| Field | Value | Rule |
|---|---|---|
| Powertools defaults | `timestamp, level, message, service, function_name, function_request_id, cold_start, xray_trace_id` | Always |
| `correlation_id`, `env` | O-2; `ENVIRONMENT` | Always |
| `route`, `method`, `status`, `duration_ms` | Route **template**, not the raw path | `api` only |
| `actor_app_user_id`, `actor_sub` | `app_user.id`; Cognito `sub` | Pseudonymous ids only |
| `stripe_account_ref`, `stripe_account_id` | Registry id; `acct_…` | Set by the Stripe adapter; not secrets |
| `stripe_key`, `stripe_operation`, `stripe_request_id`, `stripe_error_class`, `stripe_event_id`, `event_type`, `stripe_latency_ms` | `api` or `worker`; `req_…`; `evt_…` | One `stripe.call` line per call |
| `outbox_id`, `notification_id`, `template`, `sqs_message_id` | Row and queue ids | Worker and jobs |
| **Never logged** | Email, phone, names, date of birth, `medical_notes`, addresses, aid document names, request or response bodies, `Authorization` and `Stripe-Signature` headers, any secret or Stripe key, card data | A CI test sends requests carrying canary PII and fails if a canary appears in captured logs. The adapter strips headers from errors (ADR-06 f). |

### 2.3 Metrics

AWS-native metrics cost nothing extra. Custom series come from EMF.

| Metric | Type | Dimensions | Source | Why |
|---|---|---|---|---|
| PaymentSucceeded | Counter | Purpose (tuition, book_fee, donation, donation_scheduled, membership) | `worker`, EMF | Revenue sanity (FR-3, FR-6). By account: Logs Insights on `payment.result` |
| PaymentFailed | Counter | Reason (card_declined, insufficient_funds, expired_card, authentication_required, processing_error, other) | `worker`, EMF | Failure spikes (STR-16). By purpose: Logs Insights |
| StripeEventOutcome | Counter | Outcome (accepted, ignored_account, rejected_unknown_account, rejected_pending, rejected_deactivated, rejected_other, bad_signature, cross_account) | `api` receive(), EMF; `cross_account` from the `worker` handler (03 E-4) | Unknown or deactivated accounts, signature failures, cross-account references (ADR-13, FR-16, NFR-30) |
| StripeEventIngestLag | Timer (s) | – | `api`: received − event `created` | Stripe delivery delay or retries |
| StripeEventProcessLag | Timer (s) | – | `worker`: handled − received | Event freshness SLO |
| StripeApiLatency | Timer (ms) | Key (api, worker) | Stripe adapter | Stripe is a p99 cause (as-is StripeService p99 4.1 s, NFR-5). Per account × operation: Logs Insights |
| ApiLatency | Timer (ms) | RouteClass (`standard`, `stripe` = the 11 routes of 02 API-R2) | `api` middleware, EMF | The split NFR-26 target (08 P2-15). API Gateway `Latency` cannot split by route without paid detailed metrics |
| StripeApiError | Counter | Key | Stripe adapter | Stripe or NAT trouble |
| StripePermissionError | Counter | Key | Adapter, on 403 `permission_error` | Key under-scoped (ADR-06 a) |
| DestinationEnabled | Gauge 0/1 | – | `jobs`, 15 min | MON-3 |
| OutboxPending, OutboxOldestAgeSeconds, OutboxDead | Gauge | – | `outbox-sweeper`, 5 min | Money intent not delivered or given up (ADR-11, 03 §8) |
| ReconciliationMismatch | Counter | Kind (subscription, payment, receipt, event_gap, account_health) | `reconciliation`, daily | Mirror drift and unreachable accounts (STR-2, STR-4, 03 R-8) |
| NotificationOutcome | Counter | Status (sent, failed, bounced, complaint) | Notifier and SES-event handler | MON-4, MON-5 |
| JobCompleted | Counter | Job (scheduled-donations, tuition-scanner, reconciliation, housekeeping; the schedule names of 01 §4) | `jobs`, end of run | Dead-man's switch (STR-9, STR-10) |
| SyntheticOk | Gauge 0/1 | – | `jobs`, 5 min | Availability seen from outside the API (NFR-26) |
| API `Count`, `4xx`, `5xx`, `Latency`, `IntegrationLatency` | AWS/ApiGateway | ApiId | HTTP API | NFR-5, NFR-8. Per route: access-log Logs Insights (07 Q-18) |
| Lambda `Errors`, `Throttles`, `Duration` p99, `ConcurrentExecutions` | AWS/Lambda | FunctionName | Lambda | REQ-1, NFR-7. Cold starts: Logs Insights on `REPORT` `initDuration` |
| SQS depth and `ApproximateAgeOfOldestMessage` | AWS/SQS | QueueName (5 queues + 6 DLQs incl. `scheduler-dlq`) | SQS | Queue depth and age, DLQ count |
| RDS `CPUUtilization`, `DatabaseConnections`, `FreeableMemory`, `FreeStorageSpace`, `CPUCreditBalance` | AWS/RDS | DBInstanceIdentifier | RDS | NFR-10 (as-is min free memory 88 MB) |
| SES `Send`, `Bounce`, `Complaint`, `Reject`, `Reputation.*Rate` | AWS/SES | – | SES | NFR-11 (3 bounces, 0 complaints in 30 d) |
| NAT `ErrorPortAllocation`, `BytesOutToDestination` | AWS/NATGateway | NatGatewayId | Prod NAT | Single egress to Stripe, SES, SQS (ADR-01) |
| EMF `EMFParsingErrors`, `EMFValidationErrors` | AWS/Logs | LogGroupName | Logs | Silent metric loss |

### 2.4 SLOs and alarms

| SLO [PROPOSED] | SLI | Target | Source |
|---|---|---|---|
| Availability | 1 − `5xx` / `Count` on the HTTP API | ≥ 99.5 % a month, about 1,300 failed of about 260k requests (as-is 98.18 %) | NFR-26, NFR-8, NFR-2 |
| Latency | `ApiLatency` p99 per route class, hourly | Standard routes < 1 s; the 11 routes that wait on Stripe < 3 s (08 P2-15; the 11th is the membership withdraw, 08 P2-44). Report the share of hours that meet each (as-is p99 3.9 s) | NFR-26, NFR-5 |
| Durability | Successful automated backups; quarterly restore drill | RPO ≤ 24 h (design ≈ 5 min) | NFR-26, NFR-13, ADR-05 |
| Stripe event freshness | `StripeEventProcessLag` p99 | < 5 min | FR-16, MON-3 |
| Notification freshness | Commit → SES accepted | 99 % < 5 min | FR-2, FR-5, MON-4 |
| Scheduled jobs | `JobCompleted` per day | Each daily job runs within 1 h of schedule | FR-8 |

Severity: **Sev1** = act the same day (money or data at risk) → `ops-critical` (portal dropdown + shared admin email). **Sev2** = next business day → `ops-warning` (portal dropdown only, O-9). **Sev3** = dashboard and weekly review, no message.

| Alarm | Condition / threshold (missing data) | Sev | Notifies | Runbook |
|---|---|---|---|---|
| `dlq-money` ×2 (`outbox.fifo`, `stripe-events.fifo` DLQs) | DLQ visible ≥ 1, 1 of 1 × 5 min (notBreaching) | 1 | ops-critical | Open the message, find the outbox or `stripe_event` row, fix the cause, redrive, confirm the row is terminal |
| `dlq-ops-alerts` | `ops-alerts` DLQ visible ≥ 1, 1 of 1 × 5 min (notBreaching) | 1 | ops-critical | The dropdown feed is failing (O-9); alarms still arrive by email. Read the `worker` error for `ops-alerts`, fix, then redrive with `StartMessageMoveTask` |
| `outbox-dead` | `OutboxDead` ≥ 1, 1 of 1 × 5 min (notBreaching) | 1 | ops-critical | Read the row's `last_error` and op (03 F-27, F-30, F-33 – F-35). Fix the cause, then reset the row to `pending`; for `idempotency_error`, reconcile by hand from the Stripe request log first |
| `stripe-api-errors` | `StripeApiError` (any key) ≥ 3 per 5 min, 2 of 3 (notBreaching) | 1 | ops-critical | Check status.stripe.com, NAT, a 401 (key rotation, ADR-14) or 429s; payment routes answer 503 meanwhile (03 F-08 – F-11, F-33) |
| `stripe-cross-account` | `StripeEventOutcome` cross_account ≥ 1 (notBreaching) | 1 | ops-critical | Security incident: compare the event's account with the row's `sabeel_ref`; check the registry; if unexplained, follow the org-key compromise runbook (ADR-06 f; 03 F-31) |
| `stripe-destination-disabled` | `DestinationEnabled` < 1, 1 of 2 × 15 min (breaching) | 1 | ops-critical | Org Dashboard → event destination → enable or fix the URL; run the gap backfill |
| `stripe-permission-error` | `StripePermissionError` ≥ 1, 1 of 1 × 5 min (notBreaching) | 1 | ops-critical | Read the `stripe.call` line (key, operation, account); add the missing permission (403-driven) or fix the context |
| `outbox-stuck` | `OutboxOldestAgeSeconds` max > 600, 2 of 3 × 5 min (breaching) | 1 | ops-critical | Check `jobs` errors, the outbox queue and Stripe status; run the sweep by hand |
| `api-5xx-fast` | 5xx % > 5 and requests ≥ 10, 2 of 3 × 5 min (notBreaching) | 1 | ops-critical | Group errors by `correlation_id` in Logs Insights; check throttles, RDS, NAT; roll back the last deploy |
| `synthetic-failing` | `SyntheticOk` < 1, 2 of 3 × 5 min (breaching) | 1 | ops-critical | Call `/v1/health` by hand; the body names the failing hop (DNS, TLS, DB) |
| RDS event subscription | Failover, failure, low storage, backup failure | 1 | ops-critical | Check Multi-AZ status; for backup failure take a manual snapshot |
| `dlq-async` ×3 (`notifications`, `ses-events`, `scheduler-dlq`) | DLQ visible ≥ 1 (notBreaching) | 2 | ops-warning | Same as `dlq-money`; then resend from the admin list (`/v1/admin/notifications`) or re-run the job for its date |
| `queue-age` ×2 (`stripe-events.fifo`, `notifications`) | Oldest message > 600 s, 3 of 5 × 1 min (notBreaching) | 2 | ops-warning | Check `worker` errors and concurrency |
| `stripe-event-unknown-account` | Outcome rejected_unknown_account ≥ 1 per hour | 2 | ops-warning | Find the account in the log; register it (FR-15) or add it to the ignore list (`/v1/admin/ignored-stripe-accounts`, 08 P2-5). `ignored_account` never alarms |
| `stripe-bad-signature` | Outcome bad_signature ≥ 10 per 5 min | 2 | ops-warning | Compare with the last secret roll (ADR-14); otherwise probe noise |
| `api-5xx-slow` | 5xx % > 1 and requests ≥ 20, 4 of 6 × 1 h | 2 | ops-warning | As `api-5xx-fast`, over a longer window |
| `api-p99-high` | `ApiLatency` (standard) p99 > 1000 ms, 2 of 3 × 1 h (notBreaching) | 2 | ops-warning | Check cold starts; ADR-01 fallbacks |
| `api-p99-stripe-high` | `ApiLatency` (stripe) p99 > 3000 ms with ≥ 20 requests (metric math on SampleCount), 2 of 3 × 6 h (notBreaching; 08 P2-15) | 2 | ops-warning | Compare with `StripeApiLatency` and status.stripe.com; check cold starts |
| `lambda-throttles` | `api` `Throttles` ≥ 1, 2 of 3 × 5 min | 2 | ops-warning | Check the account quota and reserved concurrency (REQ-1) |
| `rds-pressure` ×5 | CPU > 80 %, connections > 50 (cap 56, 01 A-9), free memory < 150 MB, `CPUCreditBalance` < 20: 3 of 5 × 5 min; free storage < 4 GB | 2 | ops-warning | Find the heavy query; look for a connection leak or a rogue client; credits: consider a larger class (08 CR-4); thresholds tuned after 30 days |
| `nat-anomaly` ×2 | NAT `ErrorPortAllocation` ≥ 1 per 5 min; `BytesOutToDestination` > 2 GB per day (notBreaching) | 2 | ops-warning | Find the caller in VPC flow logs; a bulk job should use the S3 gateway endpoint (08 CR-8) |
| `reconciliation-mismatch` | `ReconciliationMismatch` > 0 per day (incl. `account_health`) | 2 | ops-warning | Read the findings (`reconciliation_finding`); fix the mirror row from Stripe; an `account_health` finding means the account went `pending (unreachable)` (03 F-32) |
| `job-missed` ×4 | `JobCompleted` < 1 per day for each daily job (breaching) | 2 | ops-warning | Check the Scheduler schedule and `jobs` log; rerun, which is idempotent per (job, date) |
| `notification-failed` | Outcome failed ≥ 1 per hour | 2 | ops-warning | Read the row's error; fix the template or address; resend |
| `email-complaint` | Outcome complaint ≥ 1 per day | 2 | ops-warning | Confirm suppression; contact the person by phone |
| `emf-errors` | `EMFParsingErrors` + `EMFValidationErrors` ≥ 1 per 5 min | 2 | ops-warning | Find the bad metric in the log; metrics are being lost |
| `secret-access-denied` | CloudTrail metric filter: `GetSecretValue` with `AccessDenied` ≥ 1 | 2 | ops-warning | Find the principal; if unexpected, follow the org-key compromise runbook (ADR-06 f) |
| `email-bounce` | Outcome bounced ≥ 3 per day | 3 | Dashboard | Review addresses; a rate alarm would be noise at about 466 sends a month |
| `stripe-event-inactive-account` | rejected_pending or rejected_deactivated ≥ 1 per day | 3 | Dashboard | Expected after deactivation; otherwise finish onboarding |
| AWS Budgets (not a CloudWatch alarm) | 80 % and 100 % of the environment's share of the AWS credit, one budget per environment filtered by the `Environment` tag (01 §7, 08 CR-1, 08 P2-25) | 2 / 1 | ops-warning / ops-critical | Read Cost Explorer by `Component` tag; apply the 08 §4 savings |

Staff-facing alerts (disputes, refund failures, `needs_review`, early fraud warnings) are emails to the payment alerts list (§1.3 rows 20–24), not ops alarms.

### 2.5 Audit log

| Layer | What | Detail |
|---|---|---|
| App, `audit_event` | `id, occurred_at, actor_type (user, system, stripe), actor_app_user_id, action, entity_type, entity_id, stripe_account_ref, changed_fields, correlation_id` | Same transaction as the action; the app DB role has INSERT and SELECT only. Fields hold ids, enums and old → new status, never free text or PII. Viewed through `GET /v1/admin/audit-events` (permission `audit.read`). Kept 7 years after the end of the tax year, then purged through `purge_audit(before)` (05 §7, 08 P2-10). |
| Actions audited | `stripe_account.registered / verification_passed / verification_failed / deactivated / reactivated` (FR-15, ADR-06 e); `role.created / permissions_changed / assigned / revoked` (FR-11, C-2); `application.approved / rejected`; `aid.decided`; `discount.attached / detached / changed` (FR-10); `cancellation.approved`; `subscription.cancelled_by_admin`; `notification_recipients.changed` (FR-13); `student.consent_changed` (medical or photo consent given or withdrawn, 08 P2-17); `aid_document.url_issued` (NFR-21; the only audited read: views of medical notes are not logged, 08 P2-17) | Stripe-side changes and manual refunds (STR-21) are outside the app: monthly review of the org security history (ADR-06 f) |
| AWS, CloudTrail | One trail for the account (none today [CONFIRMED 2026-12-05]; it also records the legacy stack and Horilla): management events, plus S3 data events on `private` only; log-file validation; S3 with a 400-day lifecycle; a CloudWatch Logs copy kept 30 d for the §2.4 metric filter | ADR-14 relies on it to log every secret read; closes NFR-24 (today only 90-day event history) |

### 2.6 Dashboards

| Dashboard | Shows |
|---|---|
| `sabeel-ops` | All alarm states; API requests, 4xx, 5xx, throttles; p50 and p99 per route class against the 1 s and 3 s lines (08 P2-15); per-function errors, duration p99, concurrency; RDS CPU, connections, memory, storage; every queue's depth and age and its DLQ; NAT port errors and bytes; the 5-minute synthetic result; cold-start `initDuration` (Logs Insights); SLO numbers for the month |
| `sabeel-business` | Payments succeeded and failed by purpose, reason and Stripe account (Logs Insights on `payment.result`); event outcomes and the two lags; destination status; outbox age; reconciliation mismatches; job heartbeats; notifications sent, failed, bounced; registry account counts by status (Logs Insights on audit lines) |
| Saved Logs Insights queries | Failed payments by reason × purpose; rejected events by account; slowest routes by p99, 5xx and 429 counts by route (access log); idempotency replays and failed operations by route (02 Requests); requests by `correlation_id`; Stripe calls by key × account × operation (00 ADR-06 f); notification failures by template |

## 3. Phase 1 issues addressed

| Issue | Sev | Resolution |
|---|---|---|
| MON-1 | High | Resolved: §2.4, SNS topics, synthetic check |
| MON-2 | High | Resolved: no stage in any URL (NFR-17, ADR-13) |
| MON-3 | High | Resolved: `DestinationEnabled` and its alarm (ADR-13) |
| MON-4 | High | Resolved: N-1 to N-4 and the `notification-failed` and DLQ alarms |
| MON-5 | Medium | Resolved: N-7 |
| MON-6, MON-8 | Medium | Resolved: O-1 |
| MON-7 | Medium | **Partly accepted:** traces start at Lambda because HTTP API has no X-Ray support; trace id and `correlation_id` in logs link the rest (O-3) |
| MON-9 – MON-13 | Low | Moot or closed: dead IAM and template drift go away in the rebuild; legacy endpoints are deleted (ADR-06 e); SMS dropped |

## Alternatives rejected
- **EventBridge bus or Step Functions for notifications** ✗ one consumer, steps are idempotent (ADR-04).
- **SES stored templates** ✗ per-region resources, hard to snapshot-test, none used today.
- **SES → CloudWatch event destination** ✗ extra paid series; the handler already emits metrics.
- **ADOT layer, X-Ray SDK, Lambda Insights** ✗ cold-start and memory cost against p99 < 1 s (R-1); X-Ray SDK is in maintenance mode.
- **Per-route API Gateway detailed metrics** ✗ about 179 routes × 5 metrics × $0.30.
- **Stripe calls per key × account × operation as metrics** ✗ about 112 series ≈ $34 a month; a log line does the same.
- **External uptime service (paid or free)** ✗ declined by the owner (08 P2-40; R-O6).
- **Dropdown reads CloudWatch live (`DescribeAlarms`)** ✗ misses RDS events and Budgets alerts, which are not CloudWatch alarms, and keeps no history of its own.
- **SNS → `worker` direct invoke** ✗ two retries, then a destination that `StartMessageMoveTask` cannot redrive; a queue rides out a DB failover.
- **SMS** ✗ the owner chose dropdown + email (08 P2-12).

## Risks
- **R-O1** Metrics cost ≈ $18.40 a month in a design that is ≈ $9 over the $160 ceiling at list price (≈ $1 under it with the Organization's free tiers, 08 P2-23), which the owner accepts (00 R-2, 08 CR-1, 08 P2-11). There is one school, so no `School` dimension is needed (08 P2-7). Credits cover most of it (Q-27) → drop series (Stripe latency, JobCompleted) first if the credits end.
- **R-O2** One duplicate email is possible in the SES send-to-commit window → accepted; the `notification_id` tag shows duplicates.
- **R-O3** Prod rehearsals or Stripe replay could email real parents → N-10; checked in the cutover runbook.
- **R-O4** At 0.1 RPS average a 5-minute window holds about 30 requests, so rate alarms are noisy → minimum-volume guards and 1-hour windows.
- **R-O5** With no on-call (ADR-05), alarms nobody reads repeat MON-1 → every admin sees them in the portal dropdown, Sev1 also emails a shared admin address (O-9, 08 P2-12), and a monthly test alarm checks both paths (07 T-NFR-12). Nobody is obliged to respond; the Sev1 "same day" target depends on an admin looking.
- **R-O6** All monitoring runs inside the account; a region-wide failure also silences it (Q-25). Accepted by the owner: no external uptime check (08 P2-40).
- **R-O7** DMARC enforcement could block the other sender of `sabeelcenter.ca`, the staff mailboxes (the only one, 08 P2-19) → `p=none` first; SES uses its own MAIL FROM subdomain, so the root SPF stays the mailbox provider's.
- **R-O9** The dropdown needs the API and the DB, which may be down exactly when a Sev1 fires → Sev1 also emails; rows that fail to land wait in SQS (5 × 6 min) and then the DLQ, whose alarm is Sev1.
- **R-O8** EMF failure silences alarms that treat missing data as notBreaching → heartbeats (`OutboxOldestAgeSeconds`, `SyntheticOk`) use `breaching`, plus `emf-errors`. Daily dead-man's alarms fire late *(alarm evaluation range)*; the daily reconciliation also reports gaps.
- **R-O10** An Arabic email may link to a Stripe page shown in English (hosted invoice page, billing portal, Checkout; 03 OQ-S8) → checked in the sandbox; if Stripe has no Arabic, the email says the payment page is in English.
- **R-O11** Every wording change waits for the staff check of the Arabic text (08 P2-39) → the reviewer is named before phase 5; English and Arabic change in the same pull request, so CI blocks a half-done change.

## Open Questions
- **OQ-O1** (Recipients resolved 2026-12-05, 08 P2-12: every admin, in the portal's notifications dropdown; Sev1 also by email to one shared admin address; no SMS.) External uptime check resolved 2026-12-05 (08 P2-40): none; AWS-only monitoring is accepted (R-O6). Is a free external uptime check acceptable (R-O6)?
- **OQ-O2** (DNS and senders resolved 2026-12-05, 08 P2-19: records added by hand at the current DNS provider; staff mailboxes are the only other sender.) Who edits DNS for `sabeelcenter.ca` (00 OQ-2)? What else sends mail as that domain (GiveWP, WordPress, a mailbox provider)? Cognito FROM part resolved 2026-12-05 (08 P2-23): the pool and the SES identity are both in us-east-1, the setup the legacy pool already uses (`EmailSendingAccount=DEVELOPER`, current 01-architecture SES row). Does Cognito's custom FROM work with an SES identity in ca-central-1?
- **OQ-O3** (Resolved 2026-12-05: transactional only, marketing email later and out of scope, 08 P2-36; English and Arabic, 08 P2-37.) Are all emails transactional, so no unsubscribe is needed under CASL? Is French or Arabic needed?
- **OQ-O4** (Resolved 2026-11-15) A failed renewal emails the payer (row 13): Stripe sends no customer emails (Q-5), so 03 D-10 makes the app send the dunning emails (STR-16).
- **OQ-O5** (Resolved 2026-12-05: retention 7 years, 08 P2-10; reads audited for aid document downloads only, not for medical notes, 08 P2-17.) Audit retention, and does the owner want reads of `medical_notes` and aid documents audited (Q-16)?
- **OQ-O6** (Resolved 2026-12-05 by evidence, not an owner question: the portal's `src/app/api/support/route.ts` (Sabeel-Platform `origin/main` at be62d041, 2026-11-13) sends with nodemailer over SMTP (`SMTP_HOST`, `SMTP_USER`, `SUPPORT_EMAIL_FROM`) to the portal's configured support address, with Reply-To the user, a rate limit and a honeypot. It is portal-owned and does not touch the backend; which SMTP host the setting names is [UNKNOWN].) What does the portal's support email use, and where does it go (05 §3 [UNKNOWN])? It keeps working at cutover, because Amplify and the SES identity stay in this account (08 P2-25; R-3).
- **OQ-O7** (Resolved 2026-12-05, 08 P2-7: one school; no `School` dimension.) How many schools are planned (00 OQ-9)?
- **OQ-O8** (Resolved 2026-12-05, 08 P2-38: English only.) Which language is the PDF tax receipt in: English only, both languages, or the donor's language (08 P2-37)? An Arabic PDF needs a renderer that shapes Arabic and lays out right-to-left text (06 OQ-B3).
- **OQ-O9** (Resolved 2026-12-05, 08 P2-39: a machine-translated draft, checked by a staff member or volunteer named by the owner before each release.) Who writes and checks the Arabic text of the templates, and does every template change wait for it (08 P2-37)?

## Requests to other docs

Status after the 2026-11-15 review ([10-review-log.md](10-review-log.md)).

| Doc | Request | Status |
|---|---|---|
| 00-decisions | **ADR-04:** SNS may also be the SES event adapter (`ses-events` → SQS). **ADR-06 f:** accept the Stripe calls per key × account × operation view as a log query, with the metric per key only. **ADR-01 / ADR-02:** Lambda active tracing; Powertools Logger, Metrics, Tracer settings; HTTP API access logs | Accepted in 00 CR-2 (no Tracer SDK) |
| Architecture | Queues: `outbox`, `stripe-events`, `notifications`, `ses-events`, each with a DLQ. `jobs` schedules: outbox sweep 5 min, destination health 15 min, synthetic check 5 min, daily jobs. `GET /v1/health` (shallow and deep). CloudTrail bucket. Two SNS topics | Done in 01 A-1, §4, §7 (`stripe-events` and `outbox` are FIFO). One health route with a DB ping instead of two (02 §3.1) |
| Data model | `notification`, `notification_recipient` (per topic, FR-13), `email_suppression`, `audit_event` (INSERT-only grants); `correlation_id` on outbox, notification and `stripe_event` rows | Done in 05; topics split the school's lists from the donations and membership list (08 P2-7) |
| API | `/v1/health`; `/v1/admin/audit-events`; `/v1/admin/notifications` (list, resend); staff recipients CRUD; `X-Request-Id` in and out; `request_id` in error bodies | Done in 02 §2, §3.1, §3.3, C-18 |
| Stripe | `payment.result` and `stripe.call` log lines; error-class mapping for `StripePermissionError`; failed-renewal email (row 13) | Done: log lines and error mapping in 06 §2.6 – §2.7; row 13 decided (OQ-O4) |
| Security | Customer-managed KMS key for SNS; CloudTrail log validation and the secret-access filter; the PII canary test; INSERT-only audit role; DMARC rollout | CMK and CloudTrail in 01 §8.3, A-12; canary in 07 T-NFR-07; audit grants in 05 §7; the rest carried in the 10-review-log hand-off register (no Security doc yet) |
| Cost | Observability line ≈ $16 a month prod (§2.1); SES ≈ $0.05 | Done in 08 §1 (now $17.00 for metrics and alarms) |
| Migration | `NOTIFICATIONS_MODE=log` for rehearsals and replay; DNS records (custom MAIL FROM, DMARC, `stg` identity; added by hand at the DNS provider, 08 P2-19) before cutover; no sandbox exit (production access is on); the domain identity is shared with the legacy stack until switch-off (08 P2-25) | Open: no Migration doc yet; carried in the 10-review-log hand-off register |
| Testing | Template snapshots; duplicate-delivery idempotency test; SES mailbox simulator (success, bounce, complaint) in staging; log PII canary test; alarm-delivery test | Done in 07 T-FR-26, T-FR-27, T-OBX-06, T-NFR-07, T-NFR-12 |

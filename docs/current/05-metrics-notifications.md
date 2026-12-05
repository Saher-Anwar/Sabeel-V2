# 05 — Metrics, Alarms, Notifications (As-Is)

**Target:** stack `Membership-Module-Prod-Env` (samconfig `[prod]`), us-east-1. The user confirmed `[prod]` on 2026-11-11; `[dev]`, `[default]` (test), `[custom]` not read.
**Method:** read-only `list/describe/get` calls via aws-core (CloudWatch, Logs, SNS, SES v2, Lambda, API Gateway, SQS, Cognito, X-Ray, CloudFormation) and Stripe `GetWebhookEndpoints` on the three accounts. Code grep over non-test Python/TypeScript. Email addresses masked. [OWNER-CONFIRMED] = owner answer in [08-answers.md](08-answers.md).

## 1. Metrics

| Metric/Namespace | Source (code/filter/AWS) | Measures | Alarm? | Evidence |
|---|---|---|---|---|
| Custom namespaces | None | — | — | `cloudwatch:ListMetrics`, 4 pages / 1,930 metrics, all `AWS/*` [CONFIRMED] |
| Custom emission (`put_metric_data`, EMF, Powertools `Metrics`, `Tracer`, statsd, Datadog/Sentry/New Relic SDKs) | None in code | — | — | Grep of non-test `*.py`/`*.ts`: only `aws_lambda_powertools` `Logger` and `BatchProcessor` (e.g. `school_system/stripe_webhook/app.py:9-16`, `school_system/placement_processor/app.py:5-7`) [CONFIRMED] |
| AWS/Lambda (Errors, Throttles, Duration, Invocations) | AWS | 32 prod functions | No | Stack resources, `lambda:ListFunctions` [CONFIRMED] |
| AWS/ApiGateway | AWS | `prod-users-api` (`uvk15slksj`) | No | `apigateway:GetRestApis` [CONFIRMED] |
| AWS/SQS (`ApproximateNumberOfMessages`) | AWS | `PlacementQueue`, `PlacementQueueDLQ` (both depth 0 at read) | No | `sqs:GetQueueAttributes` [CONFIRMED] |
| AWS/SES (Send, Bounce, Complaint, Reject) | AWS | Account email volume | No | Namespace listed; no SES event destinations [CONFIRMED] |
| AWS/RDS, AWS/DynamoDB, AWS/Events, AWS/Logs, AWS/KMS | AWS | DB, tables, schedules, log volume | No | Namespaces listed [CONFIRMED] |
| Log metric filters | None | — | — | `logs:DescribeMetricFilters` → 0 [CONFIRMED] |
| X-Ray traces | AWS | — | — | `xray:GetSamplingRules` → `Default` only; all 32 prod Lambdas `PassThrough`; API stage `tracingEnabled: false` [CONFIRMED] |

## 2. Alarms

| Alarm | Condition | Notifies | Evidence |
|---|---|---|---|
| (none) | `DescribeAlarms`: 0 metric, 0 composite, 0 log alarms | — | `cloudwatch:DescribeAlarms` [CONFIRMED] |
| Dashboards | 0 | — | `cloudwatch:ListDashboards` [CONFIRMED] |
| Monitoring outside AWS (Stripe Dashboard alerts, uptime service) | None | — | [OWNER-CONFIRMED, 08 Q-25] |

No alarm exists for Lambda errors, API 5xx, DLQ depth, webhook failures, SES bounces/complaints, or RDS health, inside or outside AWS.

## 3. Notifications

| Trigger (business event) | Channel | Recipient type | Content summary | Sender (file:line) | Failure handling | Trigger in flows |
|---|---|---|---|---|---|---|
| Financial aid approved | SES email | Parent | Approval + discount % | `school_system/financial_service/app.py:1018` (helper `:99-104`) | try/except → log only (`:1026`) | 01 §3 #42 (`POST /v1/admin/financial_aid_applications/{id}/approve`) |
| Cancellation request approved | SES email | Parent | Cancellation approved | `financial_service/app.py:1652` | try/except → log (`:1661`) | 01 §3 #42 (`POST /v1/admin/cancellation-requests/{id}/approve`) |
| Admin direct subscription cancel | SES email | Parent | Subscription cancelled | `financial_service/app.py:1799` | try/except → log (`:1807`) | 01 §3 #42 (`POST /v1/admin/enrollments/{id}/cancel-subscription`) |
| Application submitted | SES email | Parent | Awaiting review | `school_system/student_application_service/app.py:1501` (helper `:83-87`) | try/except → log (`:1510`) | 01 §3 #42 (`POST /v1/student_applications/{id}/submit`) |
| Application submitted | SES email | Staff list (`APPLICATION_SUBMITTED_STAFF_RECIPIENTS`, `:65`; 2 hard-coded recipients, still the correct list [OWNER-CONFIRMED, 08 Q-24]) | Student, age, program, parent email | `student_application_service/app.py:1532` | try/except → log (`:1535`) | 01 §3 #42 (same submit route) |
| Application rejected | SES email | Parent | Not approved | `student_application_service/app.py:1648` | try/except → log (`:1657`) | 01 §3 #42 (`POST /v1/student_applications/{id}/reject`) |
| Application approved | SES email | Parent | Congratulations | `student_application_service/app.py:1941` | try/except → log (`:1949`) | 01 §3 #42; 03 §2.5 (`POST /v1/student_applications/{id}/approve`) |
| Membership application created / status changed | SES email | Applicant | Status update (membership active etc.) | `membership_application/app.py:136` (helper `:66`), driven by DynamoDB stream `:147-178` | try/except → `logger.exception` (`:160-174`) | 01 §3 #28–29 (stream from `POST`/`PUT /v1/membership/application`) |
| Scheduled donation payment fails (card or Stripe error) | SES email | Donor | Failure reason, schedule ID | `donation_scheduler/app.py:115` (helper `:102-124`), called `:172,:181,:219,:226` | `print` on failure only (`:123-124`) | 01 §3 #25; 03 §2.2 (EventBridge 01:00 UTC) |
| Tax receipt issued | SES raw email + PDF | Donor (app-created donations only; GiveWP issues receipts for its own donations [OWNER-CONFIRMED, 08 Q-3]) | Receipt, attached PDF | `tax_receipt/app.ts:187-188` | Store and send run in parallel (`Promise.all`, `:305`, `:398`), so a receipt can be stored without an email or vice versa; any error is caught and returned as a `statusCode: 500` object (`:493-495`). For the async `send_individual` invoke this is a normal return, so Lambda does not retry [INFERRED from async-invoke semantics] | 01 §3 #22, #24, #26, #27; 03 §2.1–2.2 |
| Cognito verification | Cognito→SES (`no-reply@`) | End user | Verify link (`CONFIRM_WITH_LINK`) | `template.yaml:1399-1442` | Cognito-managed [INFERRED] | 01 §3 #46 |
| Schools Stripe webhook events | — | — | Inbound, not outbound | `school_system/stripe_webhook/app.py:377-417` | 500 → Stripe retry; 400 bad sig | 01 §3 #37 |
| SMS | SNS SMS | — | No publish calls in code; account `MonthlySpendLimit=1` | `sns:GetSMSAttributes`; grep | N/A | none |
| Push / Slack / generic webhooks | — | — | None found in code | Grep | N/A | none |
| Portal support email | SES SMTP (from the Amplify app, not this stack) | [UNKNOWN] | [UNKNOWN] | Amplify settings `SMTP_HOST` (SES SMTP endpoint), `SUPPORT_EMAIL_FROM` [INFERRED; portal code not in repo] | [UNKNOWN] | 01 §3 #47 |
| Stripe-sent emails (receipts, failed-payment) | Stripe | Customer | None sent: accounts on Stripe defaults, no Stripe-sent customer emails [OWNER-CONFIRMED, 08 Q-5] | — | N/A | outside AWS (Stripe) |

**SES account (`sesv2:GetAccount`):** production access granted, sending enabled, 50,000/24h, 14/s, 27 sent in last 24h. Account-level suppression: `BOUNCE`, `COMPLAINT`.
**Identities:** domain `sabeelcenter.ca` (VERIFIED, DKIM SUCCESS, feedback forwarding on); one email identity (`d***@sabeelcenter.ca`, Cognito policy attached).
**Configuration sets:** `my-first-configuration-set` with **zero event destinations**. No send call passes `ConfigurationSetName` [CONFIRMED by reading the send call sites].
**Templates:** none (`sesv2:ListEmailTemplates` → 0). All bodies are inline strings.
**Cognito:** pool `us-east-1_Ndzt…` (ExistingUserPoolId), email from `Sabeel Portal <no-reply@…>`, DEVELOPER sending account, MFA OFF, SMS not configured.
**Stripe webhooks (`GetWebhookEndpoints`):**

| Account | Endpoint | Status | Events |
|---|---|---|---|
| stripe-schools | `…execute-api…/dev/v1/webhook/school` (prod API, `/dev` stage) | enabled | payment_intent.succeeded/failed, checkout.session.completed, customer.subscription.created/updated |
| stripe-schools | 4× `school-management-system-13408.bubbleapps.io` (legacy) | disabled | — |
| stripe-donations | `sabeelcenter.ca?give-listener=stripe` | enabled | payment_intent.created/canceled/payment_failed/succeeded, customer.subscription.created/deleted (re-checked with `stripe webhook_endpoints list`; matches 03 §1) |
| stripe-donations | `/v1/webhook/donations` on prod API `/dev` stage | enabled | checkout, invoice, subscription |
| stripe-programs | `…/dev/v1/webhook/programs` | `disabled` (2026-11-11) → **enabled** (2026-11-12); auto-disabled by Stripe after constant failures, re-enabled by the owner [OWNER-CONFIRMED, 08 Q-1] | subscription.created/updated |

Sources: `stripe-schools`, `stripe-donations`, `stripe-programs` MCP `stripe_api_read` on `GetWebhookEndpoints`; programs re-checked 2026-11-12 with `stripe webhook_endpoints list`.

## 4. Gaps

| Not measured / alerted | Evidence |
|---|---|
| Lambda errors, throttles, timeouts, API 5xx | 0 alarms |
| Stripe webhook 5xx / signature failures | Returns 500/400 (`stripe_webhook/app.py:383-415`); no metric or alarm |
| Payment failures (card, donation) | Donor email only for scheduled donations; no metric; `print` on email failure. Failed subscription renewals: no email from the app or from Stripe (08 Q-5) |
| Email send failures | Swallowed in every SES call site (table §3) |
| SES bounces / complaints | No config-set event destination; account suppression silently drops |
| DLQ depth (`PlacementQueueDLQ`) | No alarm (depth 0 now) |
| Log retention | All 125 log groups `retentionInDays` = NEVER |
| API access logs | Prod stage has no `accessLogSettings` |
| Distributed tracing | X-Ray `PassThrough`; no `Tracing` property in template |
| RDS CPU, storage, connections | No alarm |

## 5. Issues

| ID | Severity | Issue | Evidence | Impact |
|---|---|---|---|---|
| MON-1 | High | No CloudWatch alarms of any kind, and no monitoring outside AWS | `DescribeAlarms` = 0; none outside AWS [OWNER-CONFIRMED, 08 Q-25] | Failures are invisible unless someone looks |
| MON-2 | High | All three Stripe webhooks (schools, donations, programs) point at the `/dev` stage of the prod API | Stripe `we_1U62mMEokohsS1k5yXLyMiEH` URL | Prod payment events depend on dev-stage deployment |
| MON-3 | High | Programs webhook was auto-disabled by Stripe after constant failures and nobody was alerted; it was re-enabled by hand | Stripe `we_1SsW1XEkXvh5LHPmgE2gvMnl` `disabled` 2026-11-11, `enabled` 2026-11-12; cause [OWNER-CONFIRMED, 08 Q-1] | Membership events (a live flow per 08 Q-1) were not delivered while disabled; the failing `updated` handler (STR-2) remains, with no alert if it is disabled again |
| MON-4 | High | Email failures swallowed, log-only | `financial_service/app.py:1026,1661,1807`; `student_application_service/app.py:1510,1535,1657,1949` | Parents/staff can miss decisions with no signal |
| MON-5 | Medium | No bounce/complaint handling; config set has no destinations | `sesv2:GetConfigurationSetEventDestinations` empty; no `ConfigurationSetName` in sends | Reputation risk; suppressed addresses unseen |
| MON-6 | Medium | Log groups never expire | 125 groups, `NEVER` | Unbounded log cost, retained PII-bearing logs |
| MON-7 | Medium | No tracing | `PassThrough` ×32; `tracingEnabled: false` | Cross-service latency is unexplained |
| MON-8 | Medium | No API access logs | Prod stage has no `accessLogSettings` | No request audit trail |
| MON-9 | Low | SubscriptionFunction has SES perms + env, no send code | `template.yaml:2124-2148`; `subscription/app.py` no SES call | Dead permissions |
| MON-10 | Low | Template declares 33 Serverless functions; prod stack has 32 Lambdas | Template grep vs `ListStackResources` | Drift; likely `TestUtilityServiceFunction` gated by `IsNotProd` (`template.yaml:54`) [INFERRED] |
| MON-11 | Low | Legacy Bubble webhooks still registered (disabled) | Stripe schools account, 4 endpoints | Clutter; risk if re-enabled |
| MON-12 | Low | Donations Stripe webhook targets the marketing site | `sabeelcenter.ca?give-listener=stripe` | GiveWP's handling of donation events depends on website uptime; the AWS donations endpoint is separate [INFERRED] |
| MON-13 | Low | SMS spend cap set, no SMS code | `GetSMSAttributes` `MonthlySpendLimit=1` | Stale config |

## Open Questions

1. Answered: the user chose `[prod]` (2026-11-11). Should dev/test also be documented? (08 Q-19, no owner answer yet; carried into Phase 2)

Questions 2–7 were resolved on 2026-11-12 (08 Q-1, Q-5, Q-22, Q-24, Q-25); question 3 (receipt stored without email) was dropped as it needs log content (08 §8). The `/dev` stage decision (Q-22) is recorded in 07 as a requirement.

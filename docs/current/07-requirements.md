# 07 – Requirements (As-Is, Hello Interview style)

Scope: prod stack `Membership-Module-Prod-Env` (us-east-1). This doc describes what the system does today. It draws on 01–06 plus read-only CloudWatch `GetMetricData` for **2026-10-12 → 11-11 UTC (30 d)**: `AWS/ApiGateway` `ApiName=prod-users-api` (all traffic is on stage `dev`), `AWS/Lambda` (32 functions plus account level), `AWS/RDS`, `AWS/SES`. Also read: `lambda:GetAccountSettings`, `budgets:DescribeBudgets`, `dynamodb:ListBackups`, `backup:ListBackupPlans`, `cloudtrail:DescribeTrails`.
Tags: **[M]** MEASURED · **[I]** INFERRED (source given) · **[P]** PROPOSED-DEFAULT (no as-is target exists; placeholder to confirm) · **[OWNER-CONFIRMED]** owner answer in [08-answers.md](08-answers.md) (Q-n cited). Rows tagged [OWNER-CONFIRMED] that describe what the rebuild must do come from the owner's INTENT answers (2026-11-12). No answer used "Use default", so no row is tagged [ASSUMED-DEFAULT]. **[OWNER-REQUEST]** = owner change request in 08 (CR-1, 2026-11-14); binding for the rebuild, not an as-is fact.

## Functional Requirements
The "30-d invocations" column is the Lambda `Invocations` Sum [M].

| # | Actor | Users should be able to… | Endpoints (02) | 30-d invocations |
|---|---|---|---|---|
| FR-1 | Any user | …sign up (unique phone), sign in, keep a profile | Cognito + 3 triggers; `/v1/users[/{email}]`; `/v1/identity/parents/me` | 78 sign-ups, 340 sign-ins |
| FR-2 | Parent | …register children and apply to a program, with an aid request, documents and a saved card | `GET /v1/programs`; `/v1/students/*`; `/v1/student_applications/*` (`setup-intent`, `payment-method`, `submit`, `withdraw`); `/v1/financial_aid_applications/*` | Identity 69.6k, StudentApp 52.9k |
| FR-3 | Parent | …pay tuition (auto monthly subscription) and book fees, see attendance, request cancellation | `GET /v1/book-fees`, `POST /v1/book-fees/{book_fee_id}/checkout`; `/v1/cancellation-requests`; `GET /v1/my-children/attendance` | Financial 40.0k; BookFeeCheckout **0** |
| FR-4 | School admin | …set up programs (Stripe price), terms, schedules, classrooms, teacher roles | `/v1/admin/{stripe/products,programs,academic-terms,schedules,classrooms,teachers,students,parents}/*`; `/v1/identity/roles` | ClassroomEnrollment 66.1k (FR-4 and FR-5) |
| FR-5 | School admin | …approve/reject applications (approval charges the book fee and creates or defers the subscription), decide aid, run waitlist, enrollments, attendance, cancellations, payment status | `…/{id}/approve\|reject`; `/v1/admin/{student_applications,financial_aid_applications,waitlist,enrollments,conducted-classes,cancellation-requests,book-fees,payment-statuses,pending-subscriptions}/*` | StripeService 301 |
| FR-6 | Donor / member | …donate any amount (one-off, recurring, scheduled), buy and manage a membership or donation subscription, get CRA tax receipts. Guests may give one-off donations without an account; recurring and scheduled gifts need one [OWNER-CONFIRMED, 08 P2-14] | `/v1/products`, `/v1/checkout/{session,session-status,portal,payment-methods,setup}`, `/v1/payment-account/{accountName}/public-key`, `/v1/users/{email}/membership`, `/v1/donations/schedules/*`, `/v1/membership[/application]`, `/v1/subscription*`, `/v1/tax-receipt*` | Checkout 1,592; Subscription 8; TaxReceipt **2**. The app issues CRA receipts only for app-created donations; GiveWP issues its own [OWNER-CONFIRMED, Q-3] |
| FR-7 | Org admin | …manage products, categories, partners, the membership product, Stripe accounts, membership applications, cancellation approvals | `/v1/{products,categories,partners}/*`, `/v1/membership`, `/v1/payment-account*`, `/v1/membership/applications`, `/v1/subscription/cancellation(s)` | Product 415; MembershipApps 990. For the rebuild, Stripe account management is replaced by FR-15 [OWNER-REQUEST, 08 CR-1] |
| FR-8 | System | …mirror Stripe via webhooks, run daily jobs (01:00 donations, 07:00 tuition scanner, 10:00 polls UTC), place waitlist from SQS, send emails | `POST /v1/webhook/{accountName}`, `/v1/webhook/school`; EventBridge ×3; SQS; DynamoDB stream → SES | Webhook 193; StripeWebhook 566; Placement 209 |
| FR-9 | Member | …buy and keep a membership through this app (Checkout on `stripe-programs` + webhook updating membership state) [OWNER-CONFIRMED, Q-1; conflicts with Stripe evidence, 08 C-1]. Rebuild: the app is the only membership channel; the WordPress membership form is retired at cutover [OWNER-CONFIRMED, 08 P2-2] | `/v1/checkout/session`, `/v1/webhook/programs`, `/v1/membership[/application]` | 0 programs Checkout completions in ≈30 d (03 §1) |
| FR-10 | Org / school admin | …define discounts as configurable objects, attach or detach them per product/program (a program may offer none, some or all), and add new discount types later. The current teacher, sibling-tier and financial-aid rules follow the `financial_service` copy [OWNER-CONFIRMED, Q-11] | today: hard-coded in `classroom_enrollment_service`, `student_application_service`, `financial_service` (04 §4.3; 02 financial-aid approve row) | – |
| FR-11 | Admin | …manage access with RBAC: create roles from permissions and assign them to users; only admins assign roles [OWNER-CONFIRMED, Q-12, Q-13]; a role may be limited to program types, e.g. only Hafiz or only Weekend [OWNER-CONFIRMED, 08 P2-42] | today: `PUT /v1/users/{email}`, `/v1/identity/roles` | – |
| FR-12 | Teacher | …see only their own classes; admin endpoints are limited to Admin, SchoolAdmin, Accounting and Committee [OWNER-CONFIRMED, Q-12]. Default seeds: Committee gets content and membership review only; Accounting gets school records (read), financial aid and finance [OWNER-CONFIRMED, 08 P2-16] | today: `JWT+A*` routes (02) let Teacher through | – |
| FR-13 | School admin | …configure the staff recipients of "application submitted" emails (currently 2 hard-coded, still correct) [OWNER-CONFIRMED, Q-24] | today: `student_application_service/app.py:63-68` | – |
| FR-14 | Any user | …sign up with the phone number accepted in any of the three current locations (`validationData`, `clientMetadata`, user attributes) until the portal's actual usage is checked [OWNER-CONFIRMED, Q-23]. Checked 2026-12-05: the portal sends only the `phone_number` user attribute [CONFIRMED, Sabeel-Platform origin/main `be62d041` (2026-11-13), `src/lib/auth/cognito.ts:117-128`], so the rebuild accepts only that | PreSignUp trigger (01 §3 #4) | 78 sign-ups |
| FR-15 | Org admin | …register a Stripe account (the three accounts: donations, membership, school) by its **account ID** and publishable key, see whether it is verified, and deactivate it. No secret key is ever entered. Registering an account = add it to the Stripe organization + register the ID here [OWNER-REQUEST, 08 CR-1/AC-1]. There is one school and no more are planned, so CR-1/AC-4 (onboarding a new school) is withdrawn [OWNER-CONFIRMED, 08 P2-7]. Accounts in the org that the app must not use go on an ignore list: no calls, no alarms; more app accounts may be added later [OWNER-CONFIRMED, 08 P2-5] | today: `POST/PUT/DELETE /v1/payment-account*` with pasted secret keys (`payment_account/app.py:144-206`; 08 OC-2) | – |
| FR-16 | System | …receive Stripe events from every account through **one central path**, attribute each event to its account (and school), and reject events from unknown or deactivated accounts [OWNER-REQUEST, 08 CR-1/AC-3] | today: one endpoint per account (`POST /v1/webhook/{accountName}`, `/v1/webhook/school`; 03 §1) | Webhook 193; StripeWebhook 566 (today's per-account handlers) |

Broken today: `POST /v1/checkout/setup` (STR-14) and `PATCH /v1/categories/{name}` (API-13), neither called by the portal [OWNER-CONFIRMED, Q-15]; `subscription.updated` on donations/programs (STR-2); programs webhook auto-disabled by Stripe after constant failures, re-enabled in Nov 2026 with STR-2 unfixed (STR-3, [OWNER-CONFIRMED, Q-1]).

### Below the line (out of scope / secondary)
- Community content: announcements (346 invocations; `/v1/announcements`, `/v1/announcements/all`, `/v1/announcements/{id}`), polls (17; `/v1/poll[s]`, `/v1/poll/{pollId}[/vote]`, `/v1/user/{userEmail}/votes`), references (2; `/v1/reference[/{referenceId}]`), Ramadan config (0; `/v1/admin/ramadan-config[/{year}]`, `/v1/ramadan-config/{year}`).
- Plumbing: `/v1/customer-stripe-account*` (0), `/v1/users/{email}/sub-roles`, `MigrateFunction` (0).
- Deployed with no handler: `POST /v1/admin/student_applications/{application_id}/financial-aid` (02 §3.2 #1).
- Outside this codebase: GiveWP listener, refunds and disputes (Stripe Dashboard only, STR-21), Amplify front end.
- WordPress GiveWP site (donations, recurring billing and receipts for its own donors): out of rebuild scope; the rebuild keeps only the app's own donation Checkout [OWNER-CONFIRMED, Q-2].
- Horilla HR (RDS `horilla-hr-db`, EC2 `horilla-hr-web`): out of scope, a separate project sharing the AWS account [OWNER-CONFIRMED, Q-20].
- Disputes: handled manually in the Stripe Dashboard; Stripe Billing on defaults (Smart Retries on, no Stripe-sent customer emails, no Radar customisation) [OWNER-CONFIRMED, Q-5].
- Stripe processing fees: excluded from the total cost of ownership comparison [OWNER-CONFIRMED, Q-30].
- Marketing email (newsletters, fundraising appeals): planned for later, out of rebuild scope; every rebuild email is transactional [OWNER-CONFIRMED, 08 P2-36].
- Sales tax: no GST/HST on membership or book fees, as today; Stripe Tax stays off [OWNER-CONFIRMED, 08 P2-35].

## Non-Functional Requirements

| # | Area | As-is number | Reason / evidence | Tag |
|---|---|---|---|---|
| NFR-1 | Users | 341 Cognito users, 317 `prod-users` items; 78 sign-ups and 340 sign-ins per 30 d. Active Stripe subscriptions: schools 229, membership (programs) 71, donations 13 (corrected in review: the earlier 91/20 were counts within the 100 most recent subscriptions, not totals) | `describe-user-pool`; trigger `Invocations`; 03 §1.1 totals (`stripe subscriptions list --status active`, paged) | M |
| NFR-2 | Requests/day | 259,735 in 30 d (a review re-check with `get-metric-statistics` for 2026-10-12T00:00Z→11-11T00:00Z gives 262,357, +1.0%; the gap is [INFERRED] to be a window-boundary/time-zone offset. Calendar October = 487,148, as in 06 §5): **avg 8,658/day**, median 6,795, max **41,199** (Tue 2026-10-20) | API `Count`, 1-d period | M |
| NFR-3 | Mix and shape | 96% of invocations go to the 4 school API functions. Sat–Tue = 77% of requests; 23:00–04:00 UTC = 39% | Lambda `Invocations`; API `Count`, 1-h period | M |
| NFR-4 | Peak RPS | avg 0.10, peak hour 1.06, peak 5-min 7.7, **peak minute 38** (2,285 req at 2026-10-31 06:00 UTC; 2,084 to ClassroomEnrollment; 177 × 5xx) | API `Count` at 60 s / 300 s | M |
| NFR-5 | Latency | API p50 **56 ms**, p90 140 ms, p99 **3.9 s** (daily p99 0.5–5.3 s). Lambda Duration p99: school API 1.4–2.4 s, StripeService 4.1 s, StripeWebhook 2.4 s. Membership p99 = 3.0 s, its timeout | API `Latency` and Lambda `Duration` percentiles | M |
| NFR-6 | p99 cause | API p99 is above every hot function's Duration p99, so cold-start init in the VPC functions is the likely cause | above; 01 §2.1 | I |
| NFR-7 | Concurrency | **Account limit 10**, shared by prod and test (65 functions); max `ConcurrentExecutions` = 10, reached. **4,524 throttles** (4,515 on the 4 school functions) | `GetAccountSettings`; `Throttles` | M |
| NFR-8 | Availability | 5xx = **1.82%** (98.18% non-5xx), 4xx = 7.59%. No SLO and 0 alarms. Throttles explain about 96% of 5xx: the daily series move together (4,524 vs 4,724) | `5XXError`, `4XXError`, `Throttles` per day | M / I |
| NFR-9 | Errors | Lambda `Errors` = 36: PreSignUp 31 (duplicate-phone rejections); Membership 4 and PostAuth 1, all at Max 3,000 ms (timeouts) | `Errors`, `Duration` Max | M / I |
| NFR-10 | RDS | CPU avg 3.8%, max 52.7%; connections avg 2.9, max 21; freeable memory min 88 MB; free storage 18.3 of 20 GB; single-AZ, no proxy | `AWS/RDS` | M |
| NFR-11 | Email | 466 SES sends / 30 d (max 79/day), 3 bounces, 0 complaints. Account level (includes test and Cognito). Quota 50k/day | `AWS/SES` | M |
| NFR-12 | Consistency | **School:** strong (one Postgres transaction per request), but no capacity locks (DM-10) and Stripe calls run before COMMIT (STR-8). **Identity, content:** eventual (no `ConsistentRead` anywhere; identity split across 3 stores by email, DM-4). **Payments:** Stripe is the ledger; local mirrors are eventual and **not converging** (STR-2/3/4) | grep; 03 §5–6; 04 §6 | I |
| NFR-13 | Durability | RDS 7-day automated backups (RPO ≈ 5 min), deletion protection, 0 manual snapshots; a restore has never been tested [OWNER-CONFIRMED, Q-26]. DynamoDB: PITR off on 16 tables, 0 prod backups, 0 Backup plans, so no recovery point. S3 unversioned | `rds describe-*`; `list-backups` (only `dev-users`); `ListBackupPlans` | M / I / OWNER-CONFIRMED |
| NFR-14 | Data volume | RDS: low thousands of rows in total [OWNER-CONFIRMED, Q-7]. DynamoDB: 317 users, 277 customer mappings, 68 membership applications (04 §3) | 04 §3 `ItemCount` | M / OWNER-CONFIRMED |
| NFR-15 | Data ownership | Children: RDS `student` is the single source of truth; `users.dependants` (35 of 317 users) is migrated once and then dropped [OWNER-CONFIRMED, Q-9] | 04 §6.2 | OWNER-CONFIRMED |
| NFR-16 | Clients | The Amplify portal is the only API client [OWNER-CONFIRMED, Q-21]; it uses only `/v1/payment-account/{accountName}/public-key`, not the full record [OWNER-CONFIRMED, Q-14] | 02 header | OWNER-CONFIRMED |
| NFR-17 | Public URLs | Custom domain with no `dev` stage; Stripe webhook endpoints and the Amplify `NEXT_PUBLIC_API_URL` are re-pointed at cutover [OWNER-CONFIRMED, Q-22] | today: `…/dev/v1/…` (02 N-1) | OWNER-CONFIRMED |
| NFR-18 | Secrets at cutover | Rotate all Stripe secret keys and webhook secrets of the three accounts at cutover; they have not been rotated since `GET /v1/payment-account*` became public [OWNER-CONFIRMED, Q-4]. Under CR-1 the rolled per-account keys are never copied into the new app (NFR-29); 08 "Effect on earlier answers" | 03 §1.4, STR-1 | OWNER-CONFIRMED |
| NFR-19 | Monitoring | No monitoring today, inside or outside AWS [OWNER-CONFIRMED, Q-25]; 0 CloudWatch alarms (05). Target: every alarm appears in the portal's notifications dropdown for all admins, with email as a backup [OWNER-CONFIRMED, 08 P2-12] | 05 §2 | M / OWNER-CONFIRMED |
| NFR-20 | PCI | Cards never reach the backend (Checkout, Elements, SetupIntent), so scope is SAQ-A-like. But live secret keys are publicly readable (ARC-1) | 03 §3 | I |
| NFR-21 | PII and minors | Names, emails, phones, donor addresses, photos, aid documents. **Minors:** child name, `date_of_birth`, `gender`, `medical_notes`, attendance. Logged by `log_event=True` with no expiry; MFA off; stored in us-east-1 | `school_models/student.py:14-18`; ARC-8; MON-6 | M |
| NFR-22 | Privacy law and residency | PIPEDA applies; guardian consent is given by the parent on the application form; hosting in a Canadian region is preferred, not mandated [OWNER-CONFIRMED, Q-16]. Rebuild hosting: everything stays in us-east-1, with no second region; the Canadian preference is not applied [OWNER-CONFIRMED, 08 P2-23]. Rebuild: children's data is kept while enrolled and 7 years after the last enrolment ends, then anonymised; aid documents are deleted 7 years after their school year; parents may ask for a copy or deletion [OWNER-CONFIRMED, 08 P2-9]. Money records, tax receipts and audit are kept 7 years after the end of the tax year, then deleted; profiles are anonymised once nothing requires them [OWNER-CONFIRMED, 08 P2-10] Consent for medical info and photos is given when the child is added, separately, with time and wording version; medical notes are visible to Admin, SchoolAdmin and the child's teachers only [OWNER-CONFIRMED, 08 P2-17; replaces the application-form consent of Q-16 for these two] | today: us-east-1 (01 §0); consent columns on `student_application` (04 §3) | OWNER-CONFIRMED |
| NFR-23 | Idempotency | None on money movement (0 `idempotency_key`, no webhook event dedup); only coupon IDs and the school `PENDING` guard | 03 §4; DM-3 | M |
| NFR-24 | Auditability | No CloudTrail trail (only the default 90-day history), no API access logs, no audit tables; actor stored only in `cancellation_request.processed_by` | `DescribeTrails` = []; 05 §4 | M |
| NFR-25 | Cost | Gross $163/month (Oct, whole account), 73% VPC endpoints; net $0 (credits of $2,000/year [OWNER-CONFIRMED, Q-27]; shared across the Organization and renewed yearly with enough balance to the next renewal [OWNER-CONFIRMED, 08 P2-24]); no AWS Budget | 06 §2, COS-1; `DescribeBudgets` = none | M / OWNER-CONFIRMED |
| NFR-26 | Targets | Recovery (RTO): AZ ≤ 2 min, NAT AZ ≤ 30 min after notice, bad release ≤ 5 min, DB corruption ≤ 2 h [OWNER-CONFIRMED, 08 P2-22]; region outage: no target, wait for AWS to restore us-east-1 (no second region) [OWNER-CONFIRMED, 08 P2-23, replacing the "region ≤ 24 h" of P2-22]. Availability 99.5%; API p99 < 1 s (p99 < 3 s for the 10 routes that wait on Stripe [OWNER-CONFIRMED, 08 P2-15]); RPO 24 h on every store; cost ceiling = current run-rate, about $160/month (06 COS-1) | Owner kept the placeholder values and set the ceiling [OWNER-CONFIRMED, Q-17]; no SLO, budget or backup policy exists today | OWNER-CONFIRMED |
| NFR-27 | Stripe organization | All Stripe accounts (donations, programs, schools) belong to **one Stripe organization that Sabeel owns**. Today each account's key is copied by hand from the Dashboard into the app's database | 08 OC-1, OC-2; `payment_account/app.py:34-36, 144-169` | OWNER-CONFIRMED |
| NFR-28 | No Stripe Connect | No connected accounts, no Connect OAuth, no `Stripe-Account` header. OAuth is not needed because Sabeel owns every account. As-is complies (03 §1) | 08 OC-3, OC-4 | OWNER-CONFIRMED |
| NFR-29 | Stripe credentials | The app stores **no per-account Stripe secret or restricted key** (DB, config or code), only account IDs and publishable keys. Server-side calls use organization API key(s) (`sk_org_…`) and name the target account in `Stripe-Context` | 08 CR-1/AC-1, AC-2; today 3 accounts × 5 KMS-encrypted key fields (08 R-12) | OWNER-REQUEST |
| NFR-30 | Account isolation | Each flow's requests, jobs and events act only on its purpose's Stripe account (tuition and book fees → school; donations → donations; membership → membership). Was "one school can never act on another school's account"; there is one school [OWNER-CONFIRMED, 08 P2-7] | 08 CR-1/AC-5, P2-7 | OWNER-REQUEST, re-scoped by OWNER-CONFIRMED |
| NFR-31 | Email language | Today every email is in English [CONFIRMED: no Arabic characters in the backend code, `grep -rlP "[\x{0600}-\x{06FF}]"` over *.py/*.ts/*.js/*.html/*.json outside docs; email senders listed in 05-metrics-notifications §3]. Target: every email to a customer in English and Arabic [OWNER-CONFIRMED, 08 P2-37]; all emails transactional, marketing email later and out of scope [OWNER-CONFIRMED, 08 P2-36] | 08 P2-36, P2-37 | OWNER-CONFIRMED |

## Core Entities
- **User**: Cognito identity plus `prod-users` (email, `role[]`, membership); **Parent / Teacher**: RDS rows on the same email.
- **Student**: a minor, linked via `student_parent`.
- **Program → AcademicTerm, Schedule, Classroom**: school catalogue; each Program has a Stripe monthly price.
- **StudentApplication**: student × program; status, discount, card.
- **FinancialAidApplication**: % discount; S3 documents.
- **WaitlistEntry / Enrollment**: placement in a classroom.
- **ConductedClass / Attendance**: lesson records.
- **BookFee**: one-off fee per student × program.
- **Subscription (RDS) / PendingSubscription**: school tuition, and tuition deferred until the term starts.
- **Product / Category / Partner**: donation and membership catalogue.
- **Subscription (DynamoDB)**: donation and membership mirror.
- **MembershipApplication**: membership status flow.
- **DonationSchedule**: dated off-session charges.
- **TaxReceipt**: CRA receipt per payment.
- **PaymentAccount**: KMS-encrypted Stripe keys.
- **CustomerStripeAccount**: email × account → `cus_` id.

## Key Flows
1. **Donation:** client → `POST /v1/checkout/session` → embedded Stripe Checkout → `checkout.session.completed` → Webhook → product totals += → async TaxReceipt → PDF email.
2. **Enrolment:** parent → student → application → SetupIntent + card → submit (waitlist, SQS placement, email) → admin approve → book-fee charge + subscription create/defer → `subscription.created` webhook → RDS.
3. **Deferred tuition:** EventBridge 07:00 UTC → SubscriptionScanner → StripeService `create_subscription` → webhook → RDS.
4. **Scheduled donation:** EventBridge 01:00 UTC → DonationScheduler → off-session PaymentIntent → processed → TaxReceipt (on failure → SES notice).
5. **Membership:** apply (stream → email) → Checkout on `programs` → webhook → `Users.membership_*`. Live flow per the owner (Q-1); the endpoint was auto-disabled by Stripe and re-enabled in Nov 2026, and `subscription.updated` still fails (STR-2). See 08 conflict C-1.

## Issues

| ID | Severity | Issue | Evidence | Impact |
|---|---|---|---|---|
| REQ-1 | High | Lambda account concurrency is 10, shared by prod and test, and it is reached: 4,524 throttles in 30 d, most of the 1.82% 5xx | `GetAccountSettings`; `Throttles`; `5XXError` | 5xx under normal load; one 38-RPS minute gave 177 errors |
| REQ-2 | Medium | API p99 is 3.9 s against a p50 of 56 ms | API `Latency` | Slow first requests; 3 s function timeouts already hit |
| REQ-3 | Medium | 2 TaxReceipt invocations vs 1,592 Checkout and 193 Webhook in 30 d | Lambda `Invocations`; GiveWP issues receipts for its own donations and most recent donations come from it [OWNER-CONFIRMED, Q-3; 08 R-8] | The low count is largely explained by GiveWP; whether every app-created donation gets a receipt is not verified [I] |

## Open Questions

| # | Question | Why unknown |
|---|---|---|
| 1 | What caused the 41,199-request day and the 2,285-request minute on ClassroomEnrollment: retry loop, script, or abuse? | No API access logs |

Questions 2, 4, 5 and 6 were resolved on 2026-11-12 (08 Q-3, Q-16, Q-17, Q-7). Question 3 (request mix per endpoint) was dropped: no data source exists (08 §8). Question 1 stays open and is carried into Phase 2 (08 Q-18).

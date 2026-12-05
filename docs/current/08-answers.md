# 08 – Owner Answers (Open Questions consolidated)

Collected from the Open Questions of docs 01–07 and README (2026-11-12). Before listing, each question was checked with read-only calls (repo code, AWS describe/list/get, DynamoDB counts/projections, Stripe CLI list reads). Only what could not be answered remains in §1–§7; resolved ones are at the bottom (§8) with evidence.

**How to answer:** fill in `Answer:` under each question. Answers are recorded as [OWNER-CONFIRMED]. "Suggested default" is a guess, not a fact.

**2026-11-14 addition:** the owner clarified the Stripe account setup and filed change request CR-1 (section "Owner clarifications and change requests" below). Requests are tagged [OWNER-REQUEST]. They are binding for Phase 2 the same way INTENT answers are.

## Carried into Phase 2

No answer used "Decide in Phase 2" or "Unknown, investigate" literally. These are carried because the answer amounts to "unknown, investigate", is missing, or leaves part of the question open. They are left unchanged in the source docs.

| Q | Topic | What stays open | Why carried | Where it stays open |
|---|---|---|---|---|
| Q-18 | Requirements | Cause of the 41,199-request day and 2,285-request minute on ClassroomEnrollment | Owner: "may have been the start of school… seems very odd. Maybe there's an issue" (= unknown, investigate) | 07 Open Questions #1 |
| Q-19 | Architecture | Are dev and test in scope for documentation and the rebuild? | No answer | 05 Open Questions #1 |
| Q-23 | Architecture | Which PreSignUp fields the portal sends, and where | Answer gives an interim rule (keep all three accepted, now 07 FR-14) but not the fact | 01 Open Questions Q12 |
| Q-5 (sub) | Stripe | Default API version per account | Q-5 answer does not address it | 03 Open Questions #1 |
| Q-27 (part) | Cost | Renewal date and balance of the $2,000/year credit | Amount answered; timing not | 06 Open Questions #1 |
| Q-1 | Stripe | Which channel sells membership today | Conflict C-1 (below) | README Open Questions #1 |
| Q-13 | API | Who can assign roles | Conflict C-2 (below) | README Open Questions #2 |

## Conflicts with evidence

Neither side was overwritten: both are recorded in the docs.

| ID | Q | Owner answer [OWNER-CONFIRMED] | Evidence [CONFIRMED] | Docs that show both |
|---|---|---|---|---|
| C-1 | Q-1 | Membership is still sold through this app (Checkout on `stripe-programs` + webhook). The webhook had been disabled automatically by Stripe after constant event failures and the owner re-enabled it | Re-enable **matches**: `/dev/v1/webhook/programs` was `disabled` on 2026-11-11 and is `enabled` on 2026-11-12 (`stripe webhook_endpoints list`). "Sold through this app" **conflicts**: 0 `checkout.session.completed` events on programs in the ≈30-day event window (re-checked 2026-11-12, `stripe events list --type checkout.session.completed`); the endpoint subscribes only to `customer.subscription.created/updated`; the newest 100 subscriptions carry WordPress-form metadata (`wpsf_*`), newest created 2026-10-11. The `updated` handler still crashes (03 STR-2), so the re-enabled endpoint keeps failing on those events [INFERRED] | 03 §1, STR-3; 07 FR-9, Key Flow 5; 01 D-10, ARC-7; 05 MON-3 |
| C-2 | Q-13 | Only an Admin is allowed to assign roles (or an Admin edits the DynamoDB table) | The code lets any signed-in user write `role` through `PUT /v1/users/{email}` / `POST /v1/users` (`user/app.py:31, 105, 163-206`, 02 API-2), and Teacher/Accounting/SchoolAdmin pass the check on `POST/DELETE /v1/identity/roles` (`school_models/api_helpers.py:29, 95-102`, 02 API-5). The answer may describe policy rather than what the code allows | 02 §1 Users note, API-5; 01 ARC-2; 04 DBML `users.role` |

## Owner clarifications and change requests (2026-11-14)

The owner supplied these without a question. No earlier CR-1 or Stripe-access constraint existed in this file, so this section replaces nothing. Each fact was checked against the Phase 1 evidence; none conflicts.

### Clarified facts

| ID | Fact [OWNER-CONFIRMED] | Evidence check | Result |
|---|---|---|---|
| OC-1 | All Stripe accounts (`donations`, `programs`, `schools`, and any future school account) belong to **one Stripe organization that Sabeel owns** | Not visible in Phase 1: the account-level restricted keys used (03 Method) cannot see organization membership | No evidence either way |
| OC-2 | Today each account's API key is **copied by hand from the Stripe Dashboard into the app's database** | `POST /v1/payment-account` takes `secret_live_key` and `public_live_key` (plus optional test keys and `webhook_secret`) in the request body and stores them KMS-encrypted in DynamoDB `prod-payment-accounts` (`payment_account/app.py:34-36, 144-169`); 3 items with 5 key fields each (R-12) | Matches |
| OC-3 | **Stripe Connect may not be used**: no connected accounts, no Connect OAuth, no `Stripe-Account` header | 0 `stripe_account=` / `Stripe-Account` usages outside tests (03 §1) | Matches; the as-is code already complies |
| OC-4 | **OAuth is not needed**: Sabeel owns every account | No OAuth flow in the repo; each account has its own stored key (03 §1) | Matches |

### CR-1 [OWNER-REQUEST]: organization API key instead of per-account keys

**Request:** Remove manual per-account key handling. Use a Stripe Organization API key (`sk_org_…`) with the `Stripe-Context` header to act on each account. Store only account IDs per school/tenant. Receive events from all accounts centrally. Adding a new school must require only adding its account to the organization and registering its account ID in the app.

| AC | Acceptance criterion |
|---|---|
| CR-1/AC-1 | The app never asks for, stores or uses a per-account secret or restricted key. Per account it stores only the account ID, plus the publishable key if the browser needs one |
| CR-1/AC-2 | Every server-side Stripe call authenticates with an organization key and names its target account in `Stripe-Context` |
| CR-1/AC-3 | Events from all accounts arrive through one central path, are attributed to their account, and are rejected when they come from an unknown or deactivated account |
| CR-1/AC-4 | Onboarding a school = add its Stripe account to the organization + register its account ID in the app |
| CR-1/AC-5 | One school can never act on another school's Stripe account |
| CR-1/AC-6 | Complies with OC-3 (no Connect) |

AC-1 to AC-4 and AC-6 restate the request. AC-5 comes from the owner's design instructions of the same date. Whether organization keys and `Stripe-Context` themselves comply with the no-Connect policy (OC-3) is still to be confirmed: see `docs/proposed/00-decisions.md` OQ-5.

### Effect on earlier answers

| Earlier answer | Effect of CR-1 / OC-1 – OC-4 | Conflict? |
|---|---|---|
| Q-4: rotate all keys and webhook secrets at cutover | Still applies. At cutover each account's keys are rolled and the new values are never copied into the app; the per-account webhook endpoints are deleted, not rotated | No; refines how |
| Q-14: the portal uses only `/public-key` | The browser still needs each account's publishable key: organizations have no publishable keys (Stripe docs, "Organization API keys") | No |
| Q-22: Stripe endpoints re-pointed at cutover | Becomes: create one organization-level event destination, then delete the per-account endpoints | No |
| Q-2: GiveWP out of scope | GiveWP (`donations`) and the WordPress membership form (`programs`, C-1) use credentials outside the app; which keys they use was not read in Phase 1. CR-1 does not cover them | No; open point (00 OQ-8) |

## How the answers were applied (2026-11-12)

Answers that repeat the suggested default were treated as the owner's own answer, so they are tagged [OWNER-CONFIRMED], not [ASSUMED-DEFAULT].

| Q | Type | Applied to |
|---|---|---|
| Q-1 | FACT + INTENT | Conflict C-1; 01 D-10, ARC-7; 02 §3.2 #8; 03 §1, §2.3 diagram, §5, §6, STR-3; 05 §3, MON-3; 07 FR-9, Key Flow 5; README Top-10 #5 |
| Q-2 | INTENT | 07 Below the line; 01 service map + note; 03 §1, STR-32 |
| Q-3 | FACT | 01 service map; 03 §1; 05 §3; 07 FR-6, REQ-3 |
| Q-4 | FACT + INTENT | 02 API-1; 03 §1.4, STR-1; 07 NFR "Secrets at cutover"; README Top-10 #1 |
| Q-5 | FACT | 03 §1.4, §2.7, STR-16, STR-17, STR-21; 05 §3, §4; 07 Below the line |
| Q-6 | FACT | 04 banner, §7; DBML header and `alembic_version`; 01 §2 RDS |
| Q-7 | FACT | 04 §3; DBML header; 07 NFR "Data volume" |
| Q-8 | FACT | 04 banner, §7, DM-33; DBML header |
| Q-9 | INTENT | 07 NFR "Data ownership"; 04 §6.2; DBML `users.dependants` |
| Q-10 | FACT | 04 §1, DRIFT-M2 (plus layer build date from `lambda list-layer-versions`) |
| Q-11 | INTENT | 07 FR-10; 02 financial-aid approve row |
| Q-12 | INTENT | 07 FR-11, FR-12; 02 API-5; 04 DM-35 (new) |
| Q-13 | FACT | Conflict C-2; 01 §2 Cognito, ARC-2; 02 §1 note; DBML `users.role`; 07 FR-11 |
| Q-14 | FACT | 02 payment-account row; 07 NFR "Clients" |
| Q-15 | FACT | 02 checkout/setup and categories rows, API-6, API-13; 03 STR-14; 07 "Broken today" |
| Q-16 | INTENT | 07 NFR "Privacy law and residency" |
| Q-17 | INTENT | 07 NFR "Targets" ([P] → [OWNER-CONFIRMED]) |
| Q-18 | FACT (unknown) | Carried into Phase 2 |
| Q-19 | INTENT (no answer) | Carried into Phase 2 |
| Q-20 | INTENT | 07 Below the line; 01 D-7, ARC-12; 06 §6, COS-5 |
| Q-21 | FACT | 01 §0; 02 header; 07 NFR "Clients" |
| Q-22 | INTENT | 07 NFR "Public URLs" |
| Q-23 | FACT (interim rule) | 07 FR-14; fact carried into Phase 2 |
| Q-24 | FACT + INTENT | 05 §3; 07 FR-13 |
| Q-25 | FACT | 05 §2, MON-1; 07 NFR "Monitoring" |
| Q-26 | FACT | 01 §2 RDS; 07 NFR "Durability" |
| Q-27 | FACT | 06 §1, §2, COS-1; 07 NFR "Cost"; README summary |
| Q-28 | FACT | 06 §1, COS-4 |
| Q-29 | FACT | 06 §5, COS-7; 01 §2 CloudWatch |
| Q-30 | INTENT | 07 Below the line; 06 §5 |
| R-1 – R-20 | Evidence (§8) | Folded into the docs whose Open Questions they closed: 01 (R-1 – R-7), 02 (R-4, R-5, R-7, R-9), 03 (R-8, R-10 – R-12, R-19), 04 (R-13 – R-15, R-20), 06 (R-16, R-17) |
| OC-1 – OC-4 (2026-11-14) | FACT | 07 NFR-27, NFR-28 |
| CR-1 (2026-11-14) | OWNER-REQUEST | 07 FR-7 note, FR-15, FR-16, NFR-18 note, NFR-29, NFR-30; `docs/proposed/00-decisions.md` ADR-06, ADR-07, ADR-12 (one line), ADR-13, ADR-14 |

## Phase 2 priority order

Questions are ordered by Phase 2 impact within each topic, and topics are ordered by their most impactful question. The ten that most affect rebuild scope: Q-1, Q-2, Q-3, Q-4, Q-6, Q-7, Q-9, Q-11, Q-12, Q-16.

| Topic | Questions |
|---|---|
| Stripe | Q-1 – Q-5 |
| Data | Q-6 – Q-10 |
| API | Q-11 – Q-15 |
| Requirements | Q-16 – Q-18 |
| Architecture | Q-19 – Q-23 |
| Metrics/Notifications | Q-24 – Q-26 |
| Cost | Q-27 – Q-30 |

---

## 1. Stripe

### Q-1: Is membership still sold through this app (Checkout on `stripe-programs` + webhook), or has it moved to the WordPress site?
- Source: README Open Questions #1; 01 §6 Q1; 03 §8 Q5; 05 Q4
- Type: INTENT (the "when/why was the endpoint disabled" part is FACT)
- Why it matters: decides whether the membership flow (programs webhook, `Users.membership_*` fields, membership checkout) is rebuilt, replaced, or dropped.
- Evidence gathered: the `/dev/v1/webhook/programs` endpoint is `disabled` (created 2026-01-22); there are 0 `checkout.session.completed` events on `stripe-programs` in the last 30 days; the newest 100 subscriptions carry WordPress-form metadata (`wpsf_*`), 20 of them active, newest created 2026-10-11 [CONFIRMED]; the account itself is live (events up to 2026-11-11).
- Suggested default: WordPress is the live membership path and the app's membership flow is retired; rebuild only what the WordPress path does not cover.
- Answer: Yes, Membership is still sold trough this app. I re-enabled the stripe-programs webhook (it was automatically disabled by stripe due to constant event failures). 

### Q-2: Is the WordPress GiveWP site (the `give-listener` webhook on `stripe-donations`) in scope for the rebuild, and who owns it?
- Source: README #2; 01 §6 Q5; 03 §8 Q12
- Type: INTENT
- Why it matters: most recent donations come from it (see §8, R-8). If it stays, the new system only needs to coexist with it; if it is replaced, donations, recurring billing and receipts become new scope.
- Suggested default: out of scope (separate WordPress system); the rebuild keeps the app's own donation Checkout only.
- Answer: It's out of scope (separate WordPress system); the rebuild keeps the app's own donation Checkout only.

### Q-3: Who issues CRA tax receipts for donations made through GiveWP/WordPress?
- Source: 07 Q2; 03 §8 Q9; README #2
- Type: FACT
- Why it matters: `TaxReceipt` ran only 2 times in 30 days against 1,592 Checkout invocations; if GiveWP issues receipts, the app's receipt flow serves very few donations, and its real requirement volume is much lower.
- Suggested default: GiveWP issues receipts for its own donations; the app's `TaxReceipt` covers only app-created donations.
- Answer: GiveWP issues receipts for its own donations; the app's `TaxReceipt` covers only app-created donations.

### Q-4: Have the Stripe live secret keys and webhook secrets been rotated since `GET /v1/payment-account*` became publicly readable?
- Source: README #9; 03 §8 Q11; 02 Q1
- Type: FACT (rotation) / INTENT (plan)
- Why it matters: if not rotated, all three accounts' keys must be treated as compromised at cutover. API Gateway has no access logs, so past access cannot be checked.
- Evidence gathered: `prod-payment-accounts` holds exactly 3 items (`donations`, `programs`, `schools`), each with live/test secret and public keys and a webhook secret (DynamoDB scan with attribute-exists counts; values not read) [CONFIRMED].
- Suggested default: not rotated; rotate all keys and webhook secrets as part of cutover.
- Answer: not rotated; rotate all keys and webhook secrets as part of cutover.

### Q-5: What are the Stripe Billing and risk settings on each account (Smart Retries/dunning, cancel-after-retries, customer emails, Radar/3DS)?
- Source: 03 §8 Q7, Q8; 05 Q2; README #5, #6
- Type: FACT
- Why it matters: decides whether the new system must send failed-payment emails, handle dunning or cancellation itself, or can rely on Stripe. These settings are not exposed by the API.
- Evidence gathered: Billing Portal: `stripe-programs` has an active default configuration (payment-method update, invoice history, customer update enabled; subscription cancel, update, pause disabled); `stripe-donations` and `stripe-schools` have no configuration. Disputes ever: donations 0, programs 0, schools 1 [CONFIRMED, `stripe billing_portal configurations list`, `stripe disputes list`].
- Suggested default: Stripe defaults (Smart Retries on, no Stripe-sent customer emails, no Radar customisation); disputes handled manually in the Dashboard.
- Answer: Stripe defaults (Smart Retries on, no Stripe-sent customer emails, no Radar customisation); disputes handled manually in the Dashboard.

*Also open under Stripe (low impact, kept as a sub-question of Q-5):* default API version per account (Dashboard > Workbench). Values seen: webhook endpoints are pinned at `2025-08-27.basil` (donations), `2025-11-17.clover` (programs), `2022-11-15` (schools); donation events render at `2025-08-27.basil`. Suggested default: those values.

---

## 2. Data

### Q-6: Which Alembic revision does the prod `alembic_version` table hold, and does the prod schema match `docs/inputs/rds_schema.sql`?
- Source: 04 Q1; README #20
- Type: FACT
- Why it matters: the data model doc is built from the migrations, not from prod. Any difference changes the schema baseline for the rebuild. Needs a read of the prod database, which Phase 1 policy forbids.
- Suggested default: prod is at the head revision in `school_system/db_migrations/alembic/versions`.
- Answer: prod is at the head revision in `school_system/db_migrations/alembic/versions`.

### Q-7: How many rows are in the prod RDS (students, enrollments, student applications, financial aid, parents/teachers)?
- Source: 07 Q6; README #24
- Type: FACT
- Why it matters: sizes the data migration and the performance targets. Phase 1 policy forbids querying the prod DB.
- Suggested default: low thousands of rows in total (DynamoDB `prod-users` has 317 users; 34 of them list dependants).
- Answer: low thousands of rows in total (DynamoDB `prod-users` has 317 users; 34 of them list dependants).

### Q-8: Were migrations 0002, 0003, 0006, 0007 and 0014 run against non-empty tables?
- Source: 04 Q2; README #20
- Type: FACT
- Why it matters: they assume empty tables, so prod may hold data that does not satisfy the current constraints.
- Suggested default: prod was created on 2026-08-19 and migrated while empty, so no data was affected.
- Answer: prod was created on 2026-08-19 and migrated while empty, so no data was affected.

### Q-9: Is `users.dependants` (DynamoDB) meant to mirror the RDS `student` table, or is it a legacy field?
- Source: 04 Q6; README #21
- Type: INTENT
- Why it matters: decides whether there is one source of truth for children (RDS) or two that must be reconciled during migration.
- Evidence gathered: `dependants` exists on 35 of 317 prod users (type list, 34 non-empty); `reference1`/`reference2` exist on none of them [CONFIRMED, DynamoDB projection scan, counts only].
- Suggested default: RDS `student` is authoritative; `dependants` is legacy and is migrated once, then dropped.
- Answer: RDS `student` is authoritative; `dependants` is legacy and is migrated once, then dropped. 

### Q-10: Which `sqlmodel` version is inside the deployed SchoolModelsLayer?
- Source: 04 Q7; README #20
- Type: FACT
- Why it matters: `school_models_layer/requirements.txt:3` is unpinned, and the version decides how DRIFT-M2 behaves. Reading it needs the layer package from S3 (not permitted).
- Suggested default: the latest release at the layer's last build date.
- Answer: the latest release at the layer's last build date.

---

## 3. API

### Q-11: How should the discount rules (teacher, sibling tiers, financial aid) be defined, and which of the three copies is authoritative?
- Source: 02 Q8; README #19
- Type: INTENT
- Why it matters: the rules are duplicated in `classroom_enrollment_service`, `student_application_service` and `financial_service`; the rebuild needs one definition, and tuition amounts depend on it.
- Suggested default: the copy used by `financial_service` (what is actually charged) is authoritative; Phase 2 verifies the other two match.
- Answer: There may exist programs that do not offer any discounts and other programs that offer only some or all of them. More discounts may be added in the future as well. Therefor, discounts need to be highly configurable and attachable/detachable from products. For the discounts mentioned in this question, the copy used by `financial_service` is authorotative. 

### Q-12: Should the `Teacher` role keep access to all admin-guarded school endpoints?
- Source: 04 Q8; README #12
- Type: INTENT
- Why it matters: the code lets `Teacher` pass `require_admin` (see R-14), so 27 users hold broad access to school data. The rebuild's authorization model depends on whether that is wanted.
- Suggested default: no; teachers see only their own classes, admin endpoints are limited to Admin, SchoolAdmin, Accounting and Committee.
- Answer: no; teachers see only their own classes, admin endpoints are limited to Admin, SchoolAdmin, Accounting and Committee.; In the new system, there should be an RBAC system where the admins can create new roles based on permissions. 

### Q-13: How are roles assigned today, and who is allowed to assign them?
- Source: 02 Q6; README #12
- Type: FACT
- Why it matters: roles live in `prod-users.role`, not in Cognito groups, and no admin UI is in the repo. The rebuild needs to know whether to provide a role-management feature.
- Evidence gathered: 317 users; roles (a user may hold several): User 313, Teacher 27, Accounting 8, SchoolAdmin 8, Admin 3, Committee 2 [CONFIRMED]. Helper scripts exist (`scripts/migrate_user_roles.py`, `scripts/fix_prod_users_role_field.py`).
- Suggested default: an Admin edits the DynamoDB table or runs a script by hand.
- Answer: Only an admin is allowed to assign them or Admin edits the DynamoDB table.

### Q-14: Does the portal call `GET /v1/payment-account/{accountName}` (full record), or only `/v1/payment-account/{accountName}/public-key`?
- Source: 02 Q1; README #9
- Type: FACT
- Why it matters: the full record includes the encrypted secret keys; if only the public key is needed, the rebuild can expose just that. The front end is not in this repo.
- Suggested default: the portal uses only `/public-key`.
- Answer: the portal uses only `/public-key`

### Q-15: Does the portal call `POST /v1/checkout/setup` and `PATCH /v1/categories/{name}`? (Both fail today.)
- Source: 02 Q3; README #16
- Type: FACT
- Why it matters: if the portal calls them, there is a user-facing bug and a contract to reproduce; if not, they can be dropped.
- Suggested default: not called (or the calling screens are unused).
- Answer: not called (or the calling screens are unused).

---

## 4. Requirements

### Q-16: Which privacy law applies (PIPEDA or provincial), is guardian consent recorded for minors' `medical_notes`, and must data stay in Canada?
- Source: 07 Q4; README #37
- Type: INTENT
- Why it matters: the AWS region (currently `us-east-1`), retention, encryption and consent features all depend on it. The Stripe accounts are Canadian (country CA, CAD).
- Suggested default: PIPEDA applies; consent is given by the parent on the application form; hosting in a Canadian region is preferred but not mandated.
- Answer: PIPEDA applies; consent is given by the parent on the application form; hosting in a Canadian region is preferred but not mandated.

### Q-17: Confirm or replace the placeholder [P] non-functional targets (availability 99.5%, p99 < 1 s, RPO 24 h, cost ceiling).
- Source: 07 Q5; README #38
- Type: INTENT
- Why it matters: drives the Multi-AZ, backup and caching choices and the cost ceiling. No targets exist today.
- Suggested default: keep the [P] values; set the cost ceiling at the current run-rate (about $160 a month, see 06 COS-1).
- Answer: keep the [P] values; set the cost ceiling at the current run-rate (about $160 a month, see 06 COS-1).

### Q-18: What caused the 41,199-request day and the 2,285-request minute on ClassroomEnrollment?
- Source: 07 Q1; README #28
- Type: FACT
- Why it matters: decides whether rate limiting or caching is a requirement. API Gateway access logs and detailed metrics are off, so the cause cannot be seen (stage `dev` has no `accessLogSettings` and no method settings) [CONFIRMED]. The function logged 64,160 invocations and 0 errors in 30 days.
- Suggested default: a client retry loop or a script, not abuse.
- Answer: It may have been due to the start of the school resulting in many registrations. But that number seems very odd. Maybe there's an issue with it. 

---

## 5. Architecture

### Q-19: Are the dev and test environments in scope for documentation and for the rebuild?
- Source: 05 Q1; README #36
- Type: INTENT
- Why it matters: a Test stack (`Membership-Module-Test-Env`, its own RDS and Amplify branch `dev`) exists. Phase 2 needs to know how many environments to build.
- Suggested default: out of Phase 1 scope; Phase 2 builds prod plus one non-prod environment.
- Answer: out of Phase 1 scope; Phase 2 builds prod plus one non-prod environment.

### Q-20: Are the Horilla HR resources (RDS `horilla-hr-db`, EC2 `horilla-hr-web`) part of Sabeel's scope?
- Source: 01 Q4; 06 Q5; README #26
- Type: INTENT
- Why it matters: it adds about $35.60 a month to the account's baseline and a second database to the inventory. See R-18 for what was found.
- Suggested default: out of scope; separate project sharing the AWS account.
- Answer: out of scope; separate project sharing the AWS account.

### Q-21: Does anything other than the portal call the API (mobile app, partner, script)?
- Source: 01 Q7; README #17
- Type: FACT
- Why it matters: CORS is `*` and there are no access logs, so other clients cannot be ruled out. The `Stage` stage has had no traffic (see R-5).
- Suggested default: the portal is the only client.
- Answer: the portal is the only client.

### Q-22: Should the public URLs keep the `/dev` stage name (the API, Stripe webhook endpoints, Amplify `NEXT_PUBLIC_API_URL`)?
- Source: 05 Q7; README #17; 01 Q8
- Type: INTENT
- Why it matters: the prod API is deployed on a stage named `dev` (`template.yaml:2035`), and the Stripe webhooks for donations and schools were registered against that path on 2026-08-19. Changing the URL means re-pointing Stripe and Amplify.
- Suggested default: the new system uses a custom domain without a `dev` stage; Stripe endpoints and Amplify are updated at cutover.
- Answer: the new system uses a custom domain without a `dev` stage; Stripe endpoints and Amplify are updated at cutover.

### Q-23: Which PreSignUp fields does the portal send, and in which location (`validationData`, `clientMetadata` or user attributes)?
- Source: 01 Q12; README #14
- Type: FACT
- Why it matters: the code accepts the phone number in three places; the front end is not in this repo, so the rebuild cannot tell which one is needed.
- Suggested default: keep all three accepted until the portal is checked.
- Answer: keep all three accepted until the portal is checked.

---

## 6. Metrics/Notifications

### Q-24: Is the staff recipient list for "application submitted" emails still correct, and where should it live?
- Source: 05 Q5; README #30
- Type: FACT (is it current) / INTENT (where)
- Why it matters: the two recipients are hardcoded at `school_system/student_application_service/app.py:63-68` with a TODO to move them to config. Addresses are not recorded here.
- Suggested default: still correct; move them to configuration.
- Answer: still correct; move them to configuration

### Q-25: Is any monitoring outside AWS in use (Stripe Dashboard alerts, an uptime service)?
- Source: 05 Q6; README #30
- Type: FACT
- Why it matters: AWS has 0 CloudWatch alarms; if nothing outside AWS exists, the rebuild adds the first monitoring.
- Suggested default: none.
- Answer: none.

### Q-26: Has an RDS restore ever been tested?
- Source: 01 Q10; README #29
- Type: FACT
- Why it matters: backups are 7-day automated snapshots only (no Backup plan, no manual prod snapshot); the recovery objective depends on whether a restore actually works.
- Suggested default: never tested.
- Answer: never tested.

---

## 7. Cost

### Q-27: What AWS credits apply (programme, balance, expiry)?
- Source: 06 Q1; README #32
- Type: FACT
- Why it matters: decides when the roughly $160 a month becomes real spend.
- Suggested default: unknown; plan the budget as if there are no credits.
- Answer: We get $2,000 a year in credits.  

### Q-28: Who controls the payer (management) account, and can it enable cost-allocation tags and resource-level Cost Explorer data?
- Source: 06 Q7; README #34
- Type: FACT
- Why it matters: per-environment cost attribution is impossible without it. This account is a linked account: `ce list-cost-allocation-tags` returned AccessDenied ("Linked account doesn't have access to cost allocation tags") [CONFIRMED].
- Suggested default: the payer account is owned by the same organisation and can enable it.
- Answer: the payer account is owned by the same organisation and can enable it.

### Q-29: Which service produces the CloudWatch vended logs (3.7 → 10.1 → 7.4 GB a month)?
- Source: 06 Q4; README #27
- Type: FACT
- Why it matters: it is the only variable CloudWatch cost. Ruled out so far: VPC Flow Logs (none), WAF logging (none), CloudWatch log delivery sources (none), API Gateway access logs (not set).
- Suggested default: Amplify hosting or a Lambda-adjacent service; check Billing usage type detail.
- Answer: Lambda services. 

### Q-30: Should Stripe processing fees be part of the total cost of ownership?
- Source: 06 Q9; README #35
- Type: INTENT
- Why it matters: it changes the cost comparison between the old and the new system; the fees do not change with the rebuild.
- Suggested default: report separately from AWS cost.
- Answer: No

---

## 8. Resolved during this pass

Method: read-only calls with `AWS_PROFILE=sabeel`, region `us-east-1`; Stripe CLI `list` reads with the restricted keys (never echoed); DynamoDB reads limited to counts and projected non-PII attributes (allowed per the as-is setup). No secret value, email or account ID is recorded here.

| ID | Source | Question | Answer | Evidence |
|---|---|---|---|---|
| R-1 | 01 Q3; README #13 | How were PostConfirmation and PostAuthentication attached to the prod pool? | Attached now [CONFIRMED]; not by this repo's IaC [INFERRED, so presumably manually]. The pool resource that carries `LambdaConfig` exists only when `CreateUserPool` is true (`template.yaml:1397-1398,1541-1543`), and prod uses `ExistingUserPoolId` (`samconfig.toml [prod]`). `scripts/attach-presignup-trigger.sh` attaches PreSignUp only. | `cognito-idp describe-user-pool` (LambdaConfig: PreSignUp, PostConfirmation, PostAuthentication) |
| R-2 | 01 Q4 (secret part); README #26 | Is the `StripeCredentials` secret used? | Not recently: last accessed 2026-04-11, last changed 2026-01-22, no rotation, no tags. [CONFIRMED metadata] No reference in the repo (see 01). | `secretsmanager describe-secret` (value not read) |
| R-3 | 01 Q6; README #25 | KMS rotation and key policy for `alias/sabeel-payment-keys`? | Rotation is **disabled**. The key policy has one statement: the account root principal with `kms:*`, so access is controlled by IAM only. Key is symmetric, customer-managed, enabled, created 2026-02-17. | `kms get-key-rotation-status`, `describe-key`, `get-key-policy` |
| R-4 | 01 Q2; 02 Q4; README #15 | What backs `POST /v1/admin/student_applications/{id}/financial-aid`? | The StudentApplicationService Lambda (`AWS_PROXY`, Cognito authorizer). The function has no matching route (only `teacher-assessment`, `exempt-book-fee` and the list route exist under that path, `student_application_service/app.py:1136,1184,1238`), so calls land on the router's not-found response [INFERRED]. It is also the only deployed operation missing from `api-spec/openapi.yaml`. Creator and callers are not visible. | `apigateway get-resource --embed methods`; `grep` of `@app.*` routes |
| R-5 | 01 Q8; README #17 | Does anything call the stray `Stage` stage? | No: 0 requests in 30 days; stage `dev` had 250,862. | `cloudwatch get-metric-statistics` AWS/ApiGateway `Count`, dimensions ApiName=`prod-users-api`, Stage |
| R-6 | 01 Q11; README #27 | Why are the school Lambda log groups so large (≈3.7 GB)? | `log_event=True` is set on 8 school Lambdas, so each invocation logs the full event (request body, headers and claims, i.e. PII) [INFERRED as the cause]. Largest prod groups: Identity 1.12 GB, StudentApplication 0.93 GB, Financial 0.89 GB, ClassroomEnrollment 0.78 GB. | `school_system/{book_fee_checkout:68, stripe_service:320, placement_processor:163, subscription_scanner:127, classroom_enrollment_service:2494, student_application_service:1960, stripe_webhook:376, identity_service:651}/app.py`; `logs describe-log-groups` |
| R-7 | 02 Q2; README #11 | ID token or access token? | The **ID token**. The authorizer `JwtAuthorizer` is `COGNITO_USER_POOLS` on `Authorization` with no scopes on any of the 179 operations; a Cognito authorizer without scopes accepts ID tokens only (per AWS behaviour). | `apigateway get-authorizers`, `get-export` (security requirements `JwtAuthorizer: []`) |
| R-8 | 01 Q5; 03 Q9, Q12; README #2 | Which system creates the donation PaymentIntents? | Mostly WordPress: of the newest 100 (2026-09-29 → 2026-11-12), 42 carry GiveWP-style metadata (`Donation Post ID`, `Campaign Name`, `Sequential ID`) and 7 carry `wpsf_*` metadata [INFERRED to be GiveWP and a WordPress form plugin]; 0 are the scheduler's "Scheduled Donation to Sabeel"; 2 Checkout sessions in the last 30 days came from this app (metadata `account_name`, `product_id`, `user_email`). The WordPress listener `…?give-listener=stripe` is an enabled endpoint (created 2026-05-24). | `stripe payment_intents list`, `stripe events list --type checkout.session.completed`, `stripe webhook_endpoints list` |
| R-9 | 02 Q9; README #18 | Do `api-spec/` and `refactored-api-spec/` describe the deployed behaviour? | `api-spec/openapi.yaml` matches the deployed API on 178 of 179 method+path pairs (2 spec-only `POST /v1/test/*`, 1 deployed-only: financial-aid). `refactored-api-spec/` is a redesign with renamed paths (36 deployed operations differ), not an as-is description. Request/response bodies were not compared. | `apigateway get-export` (oas30) vs the spec files, paths normalised |
| R-10 | 03 Q3, Q4; README #4, #10 | Are `ui_mode` values valid and the restricted keys sufficient? Does `ui_mode="embedded_page"` work with the deployed SDK? | Checkout Sessions list is not permitted for the restricted keys, but events show the evidence needed: app-created sessions on `stripe-donations` completed in the last 30 days with `ui_mode` rendered as `embedded` (2) and WordPress sessions as `hosted` (3). So `checkout/app.py:151` works in prod. `checkout/requirements.txt:1` and `product/requirements.txt:1` are unpinned (other services pin `stripe==10.12.0`); the deployed version was not read. No Checkout events at all on programs and schools in 30 days. | `stripe events list --type checkout.session.completed` per account |
| R-11 | 03 Q6; README #7 | Are the two pending schools `customer.subscription.updated` events unknown subscriptions or timeouts? | They are no longer pending: 0 of the newest 100 events have `pending_webhooks > 0`. The cause was not determined (needs log content). | `stripe events list --type customer.subscription.updated` (schools) |
| R-12 | 03 Q10; README #8 | Are the `prod-payment-accounts` items exactly `donations`, `programs`, `schools` with all keys? | Yes: 3 items; each has `secret_test_key`, `secret_live_key`, `public_test_key`, `public_live_key`, `webhook_secret` (counts of 3 each; values not read). | `dynamodb scan --select COUNT --filter-expression attribute_exists(...)` |
| R-13 | 04 Q5; 01 Q12 (part); README #14 | Does the pool normalise email case? Does prod hold mixed-case emails? | The pool is case-insensitive (`UsernameConfiguration.CaseSensitive=false`, `UsernameAttributes=email`). Of 317 `prod-users` items: 0 mixed-case emails and 0 case-insensitive duplicates. DM-4 has no live impact today. | `cognito-idp describe-user-pool`; DynamoDB scan of `email` only, evaluated locally |
| R-14 | 04 Q8; README #12 | Is "Teacher" meant to pass `require_admin`? | Yes in the code: `CALLER_ROLES_ALLOWED_TO_MANAGE = {Admin, SchoolAdmin, Accounting, Teacher}` (`school_models/api_helpers.py:29`) and the error text says "Admin, School Admin, Accounting, or Teacher access required" (`:95-102`). Whether the business wants that is Q-12. | `school_system/school_models_layer/school_models/api_helpers.py` |
| R-15 | 04 Q9; README #22 | Are `customer-id-index`, `poll_id-index`, `account_name-status-index` used outside this repo? | Not in the last 30 days: ConsumedReadCapacity on all three indexes is 0, and no code in the repo queries them (they appear only at `template.yaml:1773,1808,1922`). The base table `prod-customer-stripe-accounts` had 965 read units, so it is the index that is idle. | `cloudwatch get-metric-statistics` AWS/DynamoDB with `GlobalSecondaryIndexName` |
| R-16 | 06 Q2, Q3 (the "when"); README #33 | When were the interface endpoints and the Aug 2026 RDS instances created? | Prod RDS instance created 2026-08-19 05:06 UTC; Test RDS created 2026-08-03. VPC endpoints were created in two groups: 2026-08-06 → 08-19 01:52 (DynamoDB, S3, SQS, Lambda, KMS and email endpoints) and a second set at 2026-08-19 05:02 (S3, DynamoDB, Lambda, SQS), minutes before the prod RDS instance. Which group belongs to which stack was not checked, and the output was cut at the first 10 endpoints. A manual snapshot of an earlier Test DB instance (`…schoolmodule-dbinstance…`) was taken 2026-08-03 13:38, named like a CloudFormation delete-with-snapshot [INFERRED], so the Test DB was replaced when the nested school stack was removed. The prod stripe webhook endpoints for donations and schools were also created 2026-08-19. No manual prod snapshot exists. The "why" is history only and not carried forward. | `ec2 describe-vpc-endpoints`, `rds describe-db-instances`, `describe-db-snapshots` |
| R-17 | 06 Q8; README #35 | Are the `dev` and `saher` samconfig environments deployed anywhere? | No: across all enabled regions only `us-east-1` has stacks (`Membership-Module-Test-Env`, `Membership-Module-Prod-Env`, `aws-sam-cli-managed-default`). | `cloudformation list-stacks` per region |
| R-18 | 06 Q5 (the "what"); README #26 | What are the Horilla resources? | RDS `horilla-hr-db` (db.t4g.micro, PostgreSQL 16.15, created 2026-10-29, tag `Project=horilla-hr`, private) and EC2 `horilla-hr-web` (t3.small, launched 2026-10-29). Neither is in the Sabeel stacks and the repo does not reference them [INFERRED: a separate project sharing the account]. Owner is not visible. Scope decision is Q-20. | `rds describe-db-instances`, `ec2 describe-instances` |
| R-19 | 03 Q7 (part); 05 Q2 (part) | What is configured for the Billing Portal and disputes? | See Q-5 evidence (portal configurations and dispute counts). Dunning, customer emails and Radar remain open (Q-5). | `stripe billing_portal configurations list`, `stripe disputes list` |
| R-20 | 04 Q10; 05 Q3 (part); README #23 | Do logs show the inferred write failures (PostConfirmation empty phone, poll `timestamp=None`)? | Partly: in 30 days PostConfirmation had 80 invocations and 0 errors, Polls 17 invocations and 0 errors. The error metric counts only unhandled exceptions, so failures swallowed in code are not excluded. Log content was not read (PII; outside describe/list/get). | `cloudwatch get-metric-statistics` AWS/Lambda `Invocations`, `Errors` |

### Not carried forward (no Phase 2 impact, or not obtainable from any permitted source)

| Source | Question | Reason |
|---|---|---|
| 05 Q3; README #31 | Has a tax receipt ever been stored without its email (or the reverse)? | Needs log content; the partial-failure risk is already a code fact (`tax_receipt/app.ts`, `Promise.all`). |
| 06 Q6 (remainder); README #34 | How is Amplify cost split between `main` and `dev`? | Not available per branch; the second half (cost tags) is Q-28. |
| 02 Q7; 07 Q3; README #28 | Per-route traffic mix and error rates | API Gateway detailed metrics and access logs are off (stage `dev`: no `methodSettings`, no `accessLogSettings`), so no source exists. Per-Lambda volumes are in 07. |
| 03 Q1 (remainder) | Exact default API version per account | Kept as a sub-note under Q-5. |
| Already answered in the docs | 01 Q7/Q9, 02 Q5, 03 Q2, 04 Q3/Q4, 05 Q1 (prod chosen), 06 Q6 (portal branches) | See README "Answered during this review". |

## Open Questions

Only the items in "Carried into Phase 2" remain open, including the two conflicts C-1 and C-2, which need the owner to reconcile the answer with the evidence. Q-19 still has no answer.

From 2026-11-14: CR-1 depends on the owner confirming that organization API keys and `Stripe-Context` are acceptable under the no-Connect policy (OC-3). It also depends on which credentials GiveWP and the WordPress membership form use. Both are tracked as `docs/proposed/00-decisions.md` OQ-5 and OQ-8.

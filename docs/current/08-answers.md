# 08 – Owner Answers (Open Questions consolidated)

Collected from the Open Questions of docs 01–07 and README (2026-11-12). Before listing, each question was checked with read-only calls (repo code, AWS describe/list/get, DynamoDB counts/projections, Stripe CLI list reads). Only what could not be answered remains in §1–§7; resolved ones are at the bottom (§8) with evidence.

**How to answer:** fill in `Answer:` under each question. Answers are recorded as [OWNER-CONFIRMED]. "Suggested default" is a guess, not a fact.

**2026-11-14 addition:** the owner clarified the Stripe account setup and filed change request CR-1 (section "Owner clarifications and change requests" below). Requests are tagged [OWNER-REQUEST]. They are binding for Phase 2 the same way INTENT answers are.

## Carried into Phase 2

No answer used "Decide in Phase 2" or "Unknown, investigate" literally. These are carried because the answer amounts to "unknown, investigate", is missing, or leaves part of the question open. They are left unchanged in the source docs.

| Q | Topic | What stays open | Why carried | Where it stays open |
|---|---|---|---|---|
| Q-18 | Requirements | Cause of the 41,199-request day and 2,285-request minute on ClassroomEnrollment | Owner: "may have been the start of school… seems very odd. Maybe there's an issue" (= unknown, investigate) | 07 Open Questions #1 |
| Q-19 | Architecture | Are dev and test in scope for documentation and the rebuild? | No answer. For the rebuild: prod + staging only, no Dev (P2-21, 2026-12-05) | 05 Open Questions #1 |
| Q-23 | Architecture | Which PreSignUp fields the portal sends, and where | Answer gives an interim rule (keep all three accepted, now 07 FR-14) but not the fact | 01 Open Questions Q12 |
| Q-5 (sub) | Stripe | Default API version per account | Q-5 answer does not address it | 03 Open Questions #1 |
| Q-27 (part) | Cost | Renewal date and balance of the $2,000/year credit | Amount answered; timing not. Answered 2026-12-05 (P2-24): renews yearly, the balance lasts until renewal, shared across the Organization | 06 Open Questions #1 |
| Q-1 | Stripe | Which channel sells membership today | Conflict C-1 (below). For the rebuild: app only, WordPress form retired (P2-2, 2026-12-04) | README Open Questions #1 |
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
| CR-1/AC-4 | Onboarding a school = add its Stripe account to the organization + register its account ID in the app. **Withdrawn 2026-12-05 (P2-7): there is one school and no more are planned** |
| CR-1/AC-5 | One school can never act on another school's Stripe account. **Re-scoped 2026-12-05 (P2-7): each flow acts only on its purpose's account (donations, membership, school)** |
| CR-1/AC-6 | Complies with OC-3 (no Connect) |

AC-1 to AC-4 and AC-6 restate the request. AC-5 comes from the owner's design instructions of the same date. Organization keys and `Stripe-Context` comply with the no-Connect policy (OC-3): confirmed by the owner on 2026-12-04 (P2-1 below; was `docs/proposed/00-decisions.md` OQ-5).

### Effect on earlier answers

| Earlier answer | Effect of CR-1 / OC-1 – OC-4 | Conflict? |
|---|---|---|
| Q-4: rotate all keys and webhook secrets at cutover | Still applies. At cutover each account's keys are rolled and the new values are never copied into the app; the per-account webhook endpoints are deleted, not rotated | No; refines how |
| Q-14: the portal uses only `/public-key` | The browser still needs each account's publishable key: organizations have no publishable keys (Stripe docs, "Organization API keys") | No |
| Q-22: Stripe endpoints re-pointed at cutover | Becomes: create one organization-level event destination, then delete the per-account endpoints | No |
| Q-2: GiveWP out of scope | GiveWP (`donations`) and the WordPress membership form (`programs`, C-1) use credentials outside the app; which keys they use was not read in Phase 1. CR-1 does not cover them | No; decided 2026-12-05 (P2-4): the website team checks GiveWP's Stripe connection before the first cutover rehearsal; the WordPress membership form is retired (P2-2) |

## Phase 2 owner answers (from 2026-12-04)

The owner answered the open questions of `docs/proposed/` one at a time (sources: each doc's Open Questions and the review in `docs/proposed/10-review.md`). Each answer is binding [OWNER-CONFIRMED] for Phase 2, and the "Applied to" column lists the docs updated.

| ID | Question (source) | Answer [OWNER-CONFIRMED] | Applied to |
|---|---|---|---|
| P2-1 | Are organization API keys and the `Stripe-Context` header acceptable under the no-Connect policy (OC-3, NFR-28)? (00 OQ-5, 10-review-log OQ-RV1, 10-review OQ 1) | **Yes, acceptable.** It is what CR-1 asked for: no connected accounts, no Connect OAuth, no `Stripe-Account` header | 00 OQ-5; 03 Open Questions; 09 §1, §12, §13; 10-review-log OQ-RV1; 10-review OQ 1; this file (CR-1 note, Open Questions) |
| P2-2 | Which channel(s) sell membership in the rebuild (conflict C-1)? (00 OQ-1, README #1) | **App only; retire the WordPress membership form.** The form is switched off at cutover. The existing WordPress-form subscriptions on `programs` keep billing in Stripe and are linked to app users once during cutover, with an admin confirming each email match. After cutover only app-created subscriptions grant membership; any other subscription on the membership account raises a finding | 07 FR-9; README #1; 00 ADR-13 handler rules, R-8, OQ-1, OQ-8; 01 §1 diagram; 03 §6, §9 R-3, R-S6, Open Questions; 05 DBML notes; 07 T-FR-18; 09 §13; 10-review-log §3; 10-review REV-41 |
| P2-3 | The legacy Stripe keys and webhook secrets are publicly readable (STR-1, ARC-1) and a literal `DBPassword` sits in `samconfig.toml [prod]` (DM-26): rotate before cutover or at cutover? (00 OQ-3, Q-4) | **Rotate at cutover only.** No legacy hotfix before cutover; the exposure is an accepted risk until then. At cutover every legacy Stripe key and webhook secret is rolled (ADR-06 e) and the legacy prod DB password is changed | 00 OQ-3, R-11, ADR-06 (e) step 3; 09 §13; 10-review-log §3 |
| P2-4 (2026-12-05) | The WordPress website takes donations through the GiveWP plugin on `donations`; which Stripe credentials does it use, and what happens to it when that account's keys are rolled at cutover? (00 OQ-8, R-8) | **Keep it; the website team checks.** The GiveWP form stays outside the app (Q-2) and keeps working. Whoever runs the WordPress site checks how GiveWP connects to Stripe before the first cutover rehearsal; if it uses a pasted key, it gets a new restricted key at cutover, handed to the website team and never stored in the app. The app's own donations module (FR-6) is not legacy: it stays fully in scope | 00 OQ-8, R-8, ADR-06 (e) step 3, Follow-up (Migration); 01 §1 notes; 03 Open Questions; 09 §12, §13; 10-review-log §3; this file (Q-2 effect row, Open Questions) |
| P2-5 (2026-12-05) | Does the Stripe organization contain accounts the app must never use? The org key and the org event destination cover every account in the org (00 OQ-10, R-7) | **Yes, other accounts exist; keep them in the org but ignore them.** The app keeps an ignore list: their events are dropped without an alarm and the app never calls them. The org key can still reach them (accepted risk). More accounts used by the app may be added later, through the normal registration (FR-15) | 07 FR-15; 00 ADR-06 (e) step 1, threat table, ADR-13 handler and alarms, R-7, OQ-10, Canonical names; 02 §3.1; 03 F-28; 04 metric and alarm; 05 entity list, D-1, DBML; 07 T-STR-28; 09 §6, §13; README; 10-review-log §3 |
| P2-6 (2026-12-05; superseded by P2-7) | How separate must schools be? Isolation is enforced in the application (scoped RBAC, school filters, cross-school tests), not by database row-level security (00 OQ-9, R-10, 10-review REV-31) | **App-level isolation is enough.** All schools are run by Sabeel. No row-level security; add the REV-31 safeguards: an automated check that every repository read on school-owned or person tables takes a scope, plus the cross-school test suite | 00 ADR-07 options and layer 7, R-10, OQ-9; 05 §3, R-D6; 06 §2 rules; 07 T-TEN-09; 09 §1, §4; 10-review REV-31 |
| P2-7 (2026-12-05) | How many schools are expected (00 OQ-9, 04 OQ-O7, 08-cost OQ 5)? Follow-up: keep the ability to add schools later? | **One school; simplify.** "There's only 1 school." Its weekday and weekend programs (some families attend both) are attendance options with different prices and Stripe products, not schools. The future-schools design is dropped: no `school` table or `school_id`, no school-scoped roles, no `/schools/{id}` paths, no cross-school suite; a second school would need a schema migration. **Conflict reported:** CR-1 (2026-11-14) said "adding a new school must require only…" (AC-4) and "one school can never act on another school's account" (AC-5); the owner resolved it here: AC-4 withdrawn, AC-5 re-scoped to purpose isolation. P2-6 (school isolation) no longer applies | 07 FR-15, NFR-27, NFR-30; this file CR-1/AC-4, AC-5; 00 ADR-06 (runbook, threat notes), ADR-07 (rewritten), R-10, OQ-9, Canonical names, Decisions summary; 01 §1, §5, §5.5; 02 C-3, C-4, §2, §3.1 – §3.5, mapping, Open Questions; 03 §3.1, §3.3, §3.4, §11.7, data-flow diagram, F-31, F-32; 04 N-6, metrics, R-O1, OQ-O7; 05 D-1, D-3, §1, §3, §4, §9, DBML; 06 §2; 07 T-5, T-TEN, CI sandbox; 08-cost rows 8, 11, CR-7, OQ 5; 09 §1, §4 – §6, §13; README; 10-review REV-31 |
| P2-8 (2026-12-05) | The plan promised "rollback within 24 h", but nothing copies new-system writes back to the old system (00 ADR-12, 10-review REV-13, OQ 2) | **No going back to the old system.** "We will simply back up the data and move to the new system. Once moved to the new system, there should be no going back to the old one." Applied as: a verified legacy backup before the freeze; the point of no return is enabling the org destination and rolling the legacy keys; fix-forward only after it; the legacy stack is switched off after cutover except the Cognito pool the migrate-user trigger needs [PROPOSED detail] | 00 ADR-12, ADR-06 (e) step 3, Decisions summary; 03 §3.5; 05 §9; 06 OQ-B4; 07 levels, T-MIG-06; 08-cost CR-9; 09 §12; 10-review-log §3; 10-review REV-13, OQ 2 |
| P2-9 (2026-12-05) | How long are children's and families' data kept? Today nothing is deleted (10-review REV-11, OQ 3; 05 OQ-D8) | **7 years after leaving.** Student data, attendance and homework are kept while the child is enrolled and for 7 years after the last enrolment ends, then anonymised. Aid documents are deleted 7 years after their school year; the decision and percentage are kept. Parents can ask for a copy or deletion; an admin handles it with a documented procedure. Money and receipt records: separate question | 07 NFR-22; 01 §4 housekeeping; 05 D-6, §7, OQ-D8, DBML `student`; 07 T-NFR-13, T-NFR-14; 10-review-log §3; 10-review REV-11, OQ 3 |
| P2-10 (2026-12-05) | How long are money records kept: payments, subscriptions, refunds, disputes, CRA receipts, audit and the linked donor or parent profiles? (10-review REV-11, OQ 3; 05 OQ-D8; 04 OQ-O5) | **7 years, then remove.** Kept 7 years after the end of the tax year they relate to (CRA's 6 years plus a margin; the exact CRA period is to be confirmed with the accountant), then deleted. A donor or parent profile is anonymised once it has no active subscription or membership, no children's data left and no money records within the 7 years | 07 NFR-22; 01 §7 S3 prefixes, §8 `jobs` role; 04 §2.5, OQ-O5; 05 D-6, §7, R-D8, OQ-D8; 07 T-NFR-15; 10-review-log §3; 10-review REV-11, OQ 3 |
| P2-11 (2026-12-05) | Prod plus staging costs ≈ $173/mo against the ≈ $160 ceiling (NFR-26): take savings or accept? (10-review REV-15, OQ 4; 08 OQ 2; 10-review-log OQ-RV2) | **Accept ≈ $173/mo.** No savings are taken now; the credits cover most of the gap while they last. **Reported after the answer:** the REV-15 re-pricing (staging alarms in full +$2.66, a second retained SnapStart version +$4.29) raises the estimate to ≈ $180/mo | 00 R-2, Follow-up (Cost), Decisions summary row 1; 01 A-16; 04 R-O1; 08 §1, §3, §4, CR-1, OQ 2; 09 §1, §9, §11; 10-review-log OQ-RV2; 10-review REV-15, OQ 4 |
| P2-12 (2026-12-05) | Who receives ops alarms, and how? There is no on-call (NFR-19, ADR-05). (10-review REV-14, OQ 7; 01 OQ-A1; 04 OQ-O1; 07 OQ-T7) | **All alarms appear in the portal's notifications dropdown for every admin to see, with email as a backup.** [PROPOSED] details: Sev1 (`ops-critical`) also emails one shared admin address; Sev2 (`ops-warning`) shows in the dropdown only; no SMS. The feed covers CloudWatch alarms, RDS events and Budgets alerts: both SNS topics → SQS `ops-alerts` → `worker` → `ops_alert` rows → `GET /v1/admin/alerts` (permission `ops_alerts.read`, held by Admin and SchoolAdmin by default). **Reported after the answer:** reading CloudWatch directly would miss RDS events and Budgets alerts, which are not CloudWatch alarms, so the feed needs a fifth queue. It raises `worker` reserved concurrency from 10 to 12 (DB connection cap 54 → 56, budget ≈ 60) and adds ≈ $0.36/mo per environment (one DLQ alarm, ESM polling); prod + staging is now $180.76/mo. The owner did not set a response time; the 04 severity definitions stand [PROPOSED] | 00 ADR-01, ADR-04, Canonical names, Follow-up, Decisions summary row 4; 01 A-1, A-9, §2, §4, §7, §8.1, §11, OQ-A1; 02 §2, §3.1, §4, §5; 04 O-5, O-9, §2.3, §2.4, R-O1, R-O5, R-O9, OQ-O1; 05 D-1, D-13, §1, §7, R-D1, DBML `ops_alert`; 06 §1 tree, §3 worker row, OQ-B1; 07 T-NFR-12, T-NFR-16, T-LOAD-02, T-TF-03, OQ-T7; 08 §1, §2, §3, §4; 09 §2, §4 table, §7, §9, §13; 10-review REV-14, OQ 7; 10-review-log §3; 07-requirements NFR-19 |
| P2-13 (2026-12-05) | Prod has one NAT Gateway in one AZ. If that AZ fails, all egress (Stripe, Secrets Manager, SQS, SES) stops until someone switches it by hand: add a second NAT (≈ +$40/mo) or accept? (10-review REV-14; 01 AR-1) | **Accept one NAT; switch it by hand.** [PROPOSED] details: the runbook applies `nat_az = b`; recovery ≤ 30 min after an admin notices (01 §9). `synthetic-failing` and `stripe-api-errors` (Sev1) reach admins through the dropdown and email, neither of which uses the NAT. Money is delayed, not lost: outbox rows and recorded events wait. **Reported after the answer:** if org keys support access policies (OQ-6), they allow only the NAT's Elastic IP (00 threat table), so the switch must move the same Elastic IP to the new NAT [INFERRED: Elastic IPs are regional]; 07 T-TF-03 checks this in the plan | 00 ADR-01; 01 §2 (Not used), §9, Alternatives rejected, AR-1; 07 T-TF-03; 08 §4; 09 §13; 10-review REV-14; 10-review-log §3 |
| P2-14 (2026-12-05) | Can people donate without signing in? Today's portal lets guests give on campaign pages (`/donate/[id]`, one-time or monthly, email only) and asks for sign-in on `/donate`; the design required sign-in for every checkout (02 OQ-1; 10-review REV-37, REV-09, OQ 5) | **Guests may make one-time donations; monthly (and scheduled) donations need an account,** because changing or cancelling one needs sign-in. [PROPOSED] details: a public `POST /v1/public/checkout-sessions` (donation products only, `mode=payment`, route throttle 2 rps / burst 5) plus a status poll `GET /v1/public/checkout-sessions/{id}`. The bot check is Cloudflare Turnstile, because AWS WAF (and its CAPTCHA) cannot protect an HTTP API (AWS WAFV2 API reference: protected types list REST APIs only). No Stripe Customer is created; Checkout collects the billing name and address for the CRA receipt, which is emailed to the guest. `payment_attempt.guest_email` holds the address, and guest gifts are not linked to an account created later. **Reported after the answer:** the Turnstile secret is a fourth secret per environment (+$0.40/mo each; prod + staging $181.56/mo), and guests on today's campaign pages who give monthly will be asked to sign in | 00 ADR-14, threat table, Canonical names, R-2, Follow-up, Decisions summary rows 8 and 14; 01 §1, §2, §6, §7, §8.1; 02 C-14, C-16, §2, §3.1, §4, §5, API-R2, OQ 1; 03 U-1, U-2, U-15, §7; 04 §1.3 row 10; 05 §7, §9, DBML `payment_attempt`, `tax_receipt`; 06 §1 tree, §3, OQ-B7; 07 T-FR-29, T-AUZ-05, T-LOAD-05; 08 §1, §3, §4; 09 §1, §2, §9, §13; 10-review REV-09, REV-37, OQ 5; 10-review-log §3; 07-requirements FR-6 |
| P2-15 (2026-12-05) | NFR-26 asks for API p99 < 1 s, but 10 routes wait on Stripe while the user waits (checkout start, signed-in and guest; card setup; billing portal; saved cards; status polls). Should 1 s apply to them? (02 OQ-5, API-R2; 07 OQ-T4; 10-review REV-37, OQ 5) | **A separate target: p99 < 3 s for the 10 Stripe-waiting routes; every other route keeps p99 < 1 s.** Both are measured and alarmed separately. [PROPOSED] details: an EMF metric `ApiLatency` with dimension `RouteClass` (`standard`, `stripe`), because API Gateway `Latency` cannot split by route without paid detailed metrics; `api-p99-high` moves to the standard class and a new `api-p99-stripe-high` alarm (Sev2) watches the Stripe class. **Reported after the answer:** 2 series and 1 alarm add $0.70/mo in prod, $0.28 in staging and $0.16 in Dev; prod + staging is now $182.54/mo | 02 API-R2, OQ 5; 04 §2.1 cost, §2.3, §2.4, §2.6, R-O1; 07 T-8, T-API-07, T-LOAD-01, T-LOAD-05, OQ-T4; 08 §1, §2, §3, §4, Requests; 09 §1, §7, §9; 00 R-2; 10-review REV-37, OQ 5; 07-requirements NFR-26 |
| P2-16 (2026-12-05) | Default permissions of the Committee role (2 users) and the Accounting role (8 users); today both can use every admin screen (02 OQ-2; 10-review REV-30, OQ 6) | **Committee: content and membership review only** (`content.manage`, `membership.review`; no school records, so no children's details or medical notes). **Accounting: as proposed** (`school.read`, `school.aid` including aid documents, `school.finance`). Admins can still change either role (FR-11). **Reported after the answer:** both roles see less than today; the cutover note to staff should say so | 02 §2, OQ 2; 07 T-AUZ-01; 10-review REV-30, OQ 6; 07-requirements FR-12 |
| P2-17 (2026-12-05) | Children's health data (10-review REV-32, OQ 3 follow-up; 04 OQ-O5): who sees medical notes; are reads of medical notes and aid documents logged; when is consent for medical info and photos given? | **(a) Medical notes: Admin, SchoolAdmin and the child's own teachers** (new permission `school.medical`); Accounting no longer sees them; guardians see their own children's notes. **(b) Read log: aid document downloads only** (already audited as `aid_document.url_issued`); views of medical notes are not logged. **(c) Consent when the child is added,** separately for medical info and photos, with time and wording version; medical notes cannot be saved without it. [PROPOSED] details: withdrawing medical consent clears the notes, withdrawing photo consent deletes the photo; the application keeps only its general guardian consent. **Conflict reported:** Q-16 [OWNER-CONFIRMED] says consent is given on the application form. P2-17 is the newer answer and is applied to medical info and photos; the application's general consent is unchanged. Legacy notes with no consented application need a decision (05 OQ-D15) | 02 §2, §3.6, §3.7, §5; 04 §2.5, OQ-O5; 05 DBML `student`, `student_application`, §9, OQ-D15; 07 T-FR-30; 10-review REV-32; 10-review-log §3; 07-requirements NFR-22 |
| P2-18 (2026-12-05) | Legacy children with medical notes or a photo but no application on which a parent consented (count unknown until the ETL dry run): drop, keep hidden until consent, or treat as consented? (05 OQ-D15, from P2-17) | **Drop it.** Notes and photos without recorded consent are not migrated; parents re-enter them when they next update the child or apply. The dry-run report counts the affected children before cutover [PROPOSED] | 05 §9, OQ-D15; 07 T-MIG-07; 10-review REV-32; 10-review-log §3 |
| P2-19 (2026-12-05) | Cutover and domain facts (00 OQ-2; 01 OQ-A3; 04 OQ-O2): how are the new DNS records managed (no Route 53 zone exists: `route53 ListHostedZones` and `route53domains ListDomains` in the legacy account return 0 [CONFIRMED 2026-12-05]); the longest acceptable portal outage during cutover; what else sends mail as @sabeelcenter.ca? | **DNS: records are added by hand at the current DNS provider** (Terraform prints them; no Route 53). **Outage: up to a full day.** **Other senders: staff mailboxes only.** [PROPOSED] details: about 8 records per environment (ACM validation CNAME, `api.` CNAME, 3 SES DKIM CNAMEs, MAIL FROM MX and SPF TXT on `mail.sabeelcenter.ca`, DMARC TXT `p=none`); the root SPF stays the mailbox provider's, since SES uses its own MAIL FROM subdomain. Q-18's cause stays unknown; the stage throttle and the peak load test cover a repeat | 00 OQ-2, ADR-12; 01 §7, OQ-A3; 04 R-O7, OQ-O2, Requests (Migration); 08 §1; 09 §12, §13; 10-review REV-13; 10-review-log §3 |
| P2-20 (2026-12-05) | Which time zone do schedules and calendar dates use? ADR-04 assumed `America/Toronto`; the charity address in the legacy config is Halifax (01 OQ-A2) | **Halifax (Atlantic): `America/Halifax`.** Every schedule (01 §4) and every school calendar date uses it; the ETL reads legacy UTC timestamps into Halifax dates | 00 ADR-04, Decisions summary row 4; 01 §4, §7, OQ-A2; 02 C-13; 03 §9; 05 §2, §9, DBML; 06 §3; 09 §13 |
| P2-21 (2026-12-05) | Is a separate Dev AWS environment wanted besides prod and staging? (08 OQ 3) | **No.** Prod and staging only (as Q-19 and ADR-09 said); developers use local Docker and Stripe sandboxes | 08 §1, §4, OQ 3 |
| P2-22 (2026-12-05) | Are the recovery targets acceptable: AZ ≤ 2 min (automatic), NAT AZ ≤ 30 min after notice, bad release ≤ 5 min, DB corruption ≤ 2 h, region ≤ 24 h? (01 OQ-A6) | **Yes, acceptable.** They are the RTO targets, tested by the quarterly restore drill | 01 §9, OQ-A6; 07-requirements NFR-26 |
| P2-23 (2026-12-05) | Which AWS region hosts the rebuild, is a backup copy kept in a second region, and which account hosts the Amplify portal? The design had ca-central-1 for the Q-16 Canadian preference; the owner asked why us-east-1 was not used (01 OQ-A4; 08 OQ 4; 10-review REV-38, REV-46) | **Keep everything in us-east-1; do not switch to another region. No second region. The Amplify app moves to the new `sabeel-prod` account.** (Amplify part superseded by P2-25: both deployments are in the legacy account, where the app already is.) [PROPOSED] details: every regional resource (Lambda, API Gateway, RDS, SQS, Cognito, SES identity, ACM certificate, Amplify) is in us-east-1; RDS backups stay in the region (14-day PITR), with no cross-Region copy and a single-Region KMS key; the Amplify app is re-created in `sabeel-prod` before rehearsal 1 and the portal domain is switched to it at cutover. **Reported after the answer:** (1) this sets aside the Canadian-region preference of Q-16, which was "preferred, not mandated", so no requirement is broken; (2) it replaces the "region ≤ 24 h" RTO accepted in P2-22: with no second region, a region outage waits for AWS to restore us-east-1, and a permanent loss of the region's data could not be recovered (00 R-12); (3) cost falls from $182.54 to $169.16/mo at 1× (≈ $159 with the Organization's free tiers, just under the $160 ceiling): RDS, NAT, SnapStart, API Gateway and log prices are lower in us-east-1, and the backup copy and replica key go (08 §1); (4) if org keys cannot take an IP policy (00 OQ-6), the ASN fallback now covers all of AWS in the US instead of Canada (10-review REV-27) | 07-requirements NFR-22, NFR-26; 00 ADR-01, ADR-05, ADR-09, ADR-12, ADR-14, threat table, R-2, R-12, Decisions summary rows 1, 5, 9; 01 A-10, A-13, §1–§3 diagrams, §6, §7, §9, §10, §11, Alternatives, AR-4, AR-5, AR-7, OQ-A4; 04 N-8, O-cost line, R-O1, OQ-O2; 05 §7, DM-28; 07 T-NFR-10; 08 §1–§5, OQ 2, OQ 4; 09 §1, §2, §3, §9, §11, §12, §13; 10-review REV-27, REV-38, REV-46; 10-review-log §3; img/01-container.drawio |
| P2-24 (2026-12-05) | Do the $2,000/yr AWS credits apply to the two new accounts (`sabeel-staging`, `sabeel-prod`) in the existing Organization, when do they renew, and how much is left? (08 OQ 1; 00 OQ-3; Q-27 part) | **Shared across the Organization, so the new accounts draw from them. They renew every year, and today's balance lasts until the next renewal.** (P2-25: there are no new accounts; the deployments use the legacy account, which already draws on the credits.) [PROPOSED] details: no credit action (00 R-4); each account's AWS Budget is set at 80 % and 100 % of its share of the credit (01 §7, 08 CR-1). **Reported after the answer:** (1) at 1× the design is $169.16/mo against $166.67/mo of credits, so about $2.49/mo is paid at list price (≈ $0 with the Organization's free tiers); (2) the legacy account draws on the same credits while both systems run: legacy ≈ $160 + staging ≈ $36 ≈ $196/mo during the build, and ≈ $329/mo once the new prod is up until the legacy stack is switched off (08 CR-9); (3) Horilla stays in the legacy account (COS-5) and keeps drawing on them after cutover | 07-requirements NFR-25; 00 R-4, OQ-3; 08 §1, CR-1, CR-2, CR-9, OQ 1; 09 §13; this file "Carried into Phase 2" (Q-27) |
| P2-25 (2026-12-05) | Are staging and prod two AWS accounts or two deployments, and which account holds them? The design had two new accounts, `sabeel-staging` and `sabeel-prod` (00 ADR-09, for Phase 1 ARC-12); the owner asked: "sabeel-staging and sabeel-prod are two DEPLOYMENTS, NOT aws accounts right?" | **Two deployments in ONE account: the existing (legacy) AWS account.** [PROPOSED] details: each deployment keeps its own VPC (10.40/20 prod, 10.41/20 staging), RDS, Cognito pool, KMS key, secrets, queues and roles; every resource name starts `sabeel-<env>-` (secrets `sabeel/<env>/`) and carries the `Environment` tag; each env's CI apply role, and every role it creates, has a permissions boundary limited to that env's prefix; one Terraform state bucket, one CloudTrail trail, budgets per environment filtered by the `Environment` cost-allocation tag (the payer admin activates it, Q-28); the existing Amplify app, SES domain identity and Cognito pool stay where they are; the migrate-user trigger reads the legacy pool in the same account. **Reported after the answer:** (1) ARC-12 (shared account, blast radius) stays open and is accepted: staging, prod, the legacy stack (until switch-off) and Horilla share the account (00 R-13); (2) it supersedes the Amplify part of P2-23: the app is not moved, since it is already in this account; (3) the account's Lambda concurrency quota is 10 (REQ-1); prod and staging reserve 56 each plus the 100 AWS keeps unreserved, so the quota must be raised to 1,000 before the first staging deploy (00 R-4); (4) the account-level settings the bootstrap adds (S3 Block Public Access, EBS default encryption, Access Analyzer) now also apply to the legacy stack and Horilla; account-level S3 BPA is limited to ACLs, because the legacy content bucket and `public-media` serve public reads through bucket policies (01 §8.3); (5) staging and prod share the SES account suppression list and sending quota (04 N-8); (6) no cost line changes (08 §1) [CONFIRMED 2026-12-05, read-only: `lambda GetAccountSettings`, `cloudtrail DescribeTrails`, `sesv2 GetAccount`/`GetEmailIdentity`, `iam ListOpenIDConnectProviders`, `accessanalyzer ListAnalyzers`, `ec2 GetEbsEncryptionByDefault`, `s3control GetPublicAccessBlock`, `ec2 DescribeVpcs`] | 00 ADR-09, ADR-12, ADR-14, Canonical names, R-4, R-13, Decisions summary rows 9, 12, 14; 01 §0 A-9, A-12, §1–§2 diagrams, §3, §7, §8, §10, §11, Alternatives, OQ-A4, OQ-A7, Requests; 04 N-8, O-7, §2.4 Budgets, §2.5 CloudTrail, OQ-O6, Requests; 06 §1; 07 test levels, T-TF-05, T-TF-07 (new), environments, OQ-T6, OQ-T8, Requests; 08 §1, OQ 4; 09 §2, §3, §11, §12, §13; 10-review-log §3; 07-requirements NFR-25 |
| P2-26 (2026-12-05) | Should the payer admin add an Organization policy (SCP) that blocks every region except us-east-1? (01 OQ-A5, region part) | **No; "no need to worry about this."** [PROPOSED] details: no region SCP; the T-NFR-10 plan check (every resource in us-east-1) stays the only guard. The payer admin's Terraform (`global/org`) only activates the cost-allocation tags | 01 §10, OQ-A5; 07 T-NFR-10 |
| P2-27 (2026-12-05) | How do people sign in to the account that holds staging and prod? Today: 6 IAM users (4 use the console), no IAM Identity Center roles [CONFIRMED 2026-12-05, `iam ListUsers`, `ListRoles`, `ListSAMLProviders`]; the design assumed Identity Center with ReadOnly, Operator and BreakGlass (01 OQ-A5) | **"Each developer has their own admin role. Don't worry about this."** Human access stays as today and is managed by the owner, outside this design. [PROPOSED] details: the design defines no human permission sets; the break-glass role stays only as the one principal the secret resource policies and the RDS master secret allow besides the app roles. **Reported after the answer:** every developer can change prod, staging, the legacy stack and Horilla, including secret resource policies (10-review REV-28); the per-env permissions boundaries (00 R-13, 07 T-TF-07) limit CI roles, not developers | 01 §8.1, OQ-A5, Requests; 00 R-13; 10-review-log §3 |
| P2-28 (2026-12-05) | Keep a category update route? The new API dropped `PATCH /categories` because Q-15 said it was unused, but the current portal's change-banner screen calls it (Sabeel-Platform origin/main `be62d041`, `src/modules/donations/api/adminMutations.ts` `useUpdateCategoryBanner` → `categoriesApi.updateCategory`) (02 OQ 7) | **Add the update back.** [PROPOSED] details: `PATCH /v1/categories/{category_id}` with `name` and `banner_upload_id`, `catalog.manage`, `If-Match` like other PATCH routes; the portal addresses it by id instead of name. **Reported after the answer:** this conflicts with Q-15 ("unused"): the portal added the screen after Q-15 was answered [INFERRED from the portal code date 2026-11-13]; the legacy handler always fails today (API-13), so the screen has never worked | 02 §3.7, §4, §4.1, OQ 7; 07 T-FR-16; 10-review-log §3 (front end) |
| P2-29 (2026-12-05) | Book-fee payment: hosted redirect (today; 0 uses in 30 days) or embedded Checkout like donations? (02 OQ 8) | **Embedded, like donations.** [PROPOSED] details: `POST /v1/book-fees/{id}/checkout-sessions` returns `client_secret` and `publishable_key`; the portal's book-fee screen uses its existing embedded Checkout component instead of redirecting to `checkout_url` | 02 §3.6, OQ 8; 10-review-log §3 (front end) |
| P2-30 (2026-12-05) | Membership cancellation: keep the request → admin approval flow (portal admin "Cancellations" tab, FR-7), or let members cancel directly? (02 OQ 9) | **Keep admin approval.** As today: the request waits until a user with `membership.review` approves or rejects it | 02 §3.7, OQ 9 |
| P2-31 (2026-12-05) | Which payment methods may parents, donors and members use? (03 OQ-S1) | **Cards and wallets: card, Apple Pay, Google Pay and Link on all three accounts, as today; no bank debit.** [PROPOSED] details: each account's Payment Method Configuration used by the app allows only these four; the `processing` state stays handled in case a slower method is ever enabled [CONFIRMED 2026-12-05, `GET /v1/payment_method_configurations` on each account: the accounts' own defaults allow card, Apple Pay and Link; donations and programs also list Bancontact and EPS (EUR only) and donations Klarna; the schools "Billing Payments" configuration has pre-authorized debit on] | 03 D-11, §4 Dashboard checklist, R-S7, OQ-S1 |
| P2-32 (2026-12-05) | Tuition: what happens when a monthly payment still fails after Stripe's retries? (03 OQ-S2 for the schools account, OQ-S3) | **The admin decides.** [PROPOSED] details: the schools account's "after all retries fail" setting is "mark the subscription as unpaid"; the enrolment stays, the parent and the payment alerts list are emailed, and a school admin drops the child or arranges payment. **Reported after the answer:** the setting is per Stripe account, so it also applies to any other subscription on the schools account | 03 §4, F-24, R-S8, OQ-S2, OQ-S3; 04 notification 20; 07 T-STR-24 |
| P2-33 (2026-12-05) | Monthly donations and memberships: what happens when a payment still fails after Stripe's retries? (03 OQ-S2 for the donations and programs accounts) | **Cancel the subscription.** [PROPOSED] details: the donations and programs accounts' "after all retries fail" setting is "cancel the subscription"; the gift stops or the membership ends (F-25), and the person is emailed so they can start again | 03 §4, F-24, F-25, R-S8, OQ-S2; 04 notification 19; 07 T-STR-24 |
| P2-34 (2026-12-05) | Tax receipts after a refund or a lost card dispute: void the receipt on a full refund or lost dispute, and on a partial refund mark it cancelled (kept on file) and issue a replacement with a new number for the net amount? (03 OQ-S4) | **Yes, void and reissue, as designed.** [PROPOSED] details: the voided receipt keeps its row and PDF (`status = voided`); the replacement has a new number and `replaces_receipt_id` pointing to the original (05 DM-14), and is emailed with `tax_receipt.issued` (04 row 10). **Reported after the answer:** the design did not cover a yearly combined receipt (`POST /v1/tax-receipts`, 02) that already lists the refunded or disputed payment. [PROPOSED] rule added: that combined receipt is voided too, and a replacement is issued from the receipts that are still live (03 F-17, F-18, F-22) | 03 OQ-S4, F-17, F-18, F-22; 07 T-STR-17, T-STR-18, T-STR-22 |
| P2-35 (2026-12-05) | Should membership fees or book fees carry GST/HST? Today nothing is taxed: Stripe Tax is off and there is no tax registration (03 OQ-S5, D-13) | **Keep as today: no tax.** [PROPOSED] details: Stripe Tax stays off on all three accounts: no `automatic_tax`, no product tax codes. **Reported after the answer:** the answer was given without an accountant's confirmation. If the fees turn out to be taxable, turning tax on needs the GST/HST registration number, a tax code per product and `automatic_tax` on the Checkout and subscription calls (03 R-S9) | 07-requirements "Below the line"; 03 D-13, R-S9, OQ-S5 |
| P2-36 (2026-12-05) | Will the app ever send newsletters or fundraising appeals by email? All 22 current emails are transactional, so CASL needs no unsubscribe link (04 OQ-O3) | **Yes, in the future, but not in the rebuild's scope.** Every email in the rebuild is transactional: no unsubscribe link and no consent records. **Reported after the answer:** when marketing email is added, CASL needs recorded consent, sender identification and a working unsubscribe. It would get its own SES configuration set, so its bounces and complaints stay apart from receipts and payment emails. Nothing is built for it now | 07-requirements NFR-31, "Below the line"; 04 N-6, OQ-O3 |
| P2-37 (2026-12-05) | Which languages must the app's emails and email templates support? (04 OQ-O3) | **English and Arabic.** [PROPOSED] details: (1) every email to a customer (parent, donor, member, applicant, guest donor) has an English and an Arabic version; staff and alarm emails stay English; (2) each person's email language is stored on their profile (`app_user.email_locale`, default English, changed through `PATCH /v1/me`); a guest donor's comes from the donation form (`locale` on `POST /v1/public/checkout-sessions`, stored on the payment attempt); (3) Arabic HTML is laid out right to left; (4) Cognito's sign-up, password-reset and invite emails carry both languages in one message, because Cognito keeps one template per pool and a new user has no saved language yet (no extra trigger); (5) CI fails if a customer template lacks either language. **Reported after the answer:** (a) the portal needs a language choice on the profile and on the guest donation form (front-end hand-off, 10-review-log §3); (b) the Stripe pages the emails link to (hosted invoice page, billing portal, Checkout) may have no Arabic: the Checkout font table in Stripe's docs names no `ar` locale [INFERRED; to be checked in the sandbox, 03 OQ-S8]; (c) still open: the language of the PDF tax receipt and who writes the Arabic text (04 OQ-O8, OQ-O9) | 07-requirements NFR-31; 02 `PATCH /v1/me`, `POST /v1/public/checkout-sessions`; 03 OQ-S8; 04 N-5, row 11, R-O10, OQ-O3, OQ-O8, OQ-O9; 05 `app_user`, `payment_attempt`, `notification`; 06 tree, OQ-B3; 07 T-FR-26; 09 §7, §12; 10-review-log §3 |
| P2-38 (2026-12-05) | Which language is the PDF tax receipt in, now that customer emails are in English or Arabic? (04 OQ-O8) | **English only.** The PDF is the legal record a CRA auditor reads; the email around it is in the donor's language. [PROPOSED] details: one PDF layout with no Arabic text, so the PDF library needs no Arabic support (06 OQ-B3) | 04 N-5, OQ-O8; 06 OQ-B3 |
| P2-39 (2026-12-05) | Who provides the Arabic text of the customer email templates, now and for later wording changes? (04 OQ-O9) | **A machine-translated draft, checked by staff before release.** [PROPOSED] details: the developer adds the machine-translated Arabic in the same change as the English; a staff member or volunteer named by the owner checks it before the release; CI blocks a customer template that lacks either language (04 N-5). **Reported after the answer:** every wording change now waits for that check (04 R-O11), and the reviewer must be named before phase 5 (09 §12) | 04 N-5, R-O11, OQ-O9; 09 §12 |
| P2-40 (2026-12-05) | Add a free external uptime check that calls the health page every 5 minutes and emails the shared admin address? All monitoring runs inside AWS (04 OQ-O1, R-O6) | **No, AWS-only monitoring is fine.** **Reported after the answer:** a region-wide AWS failure, or a problem with the account itself, also silences the alarms; nobody is told until someone notices the portal is down. Recorded as accepted (04 R-O6) | 04 R-O6, OQ-O1, Alternatives rejected |
| P2-41 (2026-12-05) | How long does an approved financial aid grant last? Today a grant has no school year or program, so it could be reused the next year (05 OQ-D13) | **One school year; parents reapply every year.** [PROPOSED] details: `financial_aid_application.start_year` holds the school year (same meaning as `program.start_year`) and is sent when the parent creates the request; a student application can link only an aid request for its program's year, enforced by the composite foreign key `(aid, parent, start_year)`; at most one live (submitted or approved) aid request per parent per school year. **Reported after the answer:** legacy aid rows have no year. The ETL takes it from the programs of the applications that link each row; a row linked to several years, or to none, becomes an ETL finding for an admin to settle | 02 `POST /v1/financial-aid-applications`, `POST /v1/student-applications`; 05 `financial_aid_application`, `student_application`, `program`, §2 bindings, ETL, OQ-D13; 07 T-FR-04 |
| P2-42 (2026-12-05) | The portal limits some school admins to program types through `sub_roles` (Weekday-School, Weekend-School, Hafiz-Boys, Hafiz-Girls), on screen only; the API never checks them, and the design dropped them. Keep the limit? (05 OQ-D5) | **"Since the new system will be RBAC where we will have a permissions list, we may create new roles where the permission may limit them to only manage certain products (like only hafiz program or only weekend program for example)."** [PROPOSED] details: a role may be limited to program types (`role_program_scope`; none = all types), enforced by the API. A role may be limited to program types (08 P2-42): it then holds only `school.*` permissions and grants them only on rows tied to a program of those types (program, term, classroom, application, enrolment, waitlist, book fee, cancellation, tuition subscription, conducted class, attendance; a student or parent through such a row). Rows tied to no single program (school settings, discount definitions, aid requests) need an unscoped role. Out-of-scope rows answer 404 (C-4); grants from several roles add up. Legacy sub-roles become scoped roles at the ETL, confirmed by an admin at cutover. **Reported after the answer:** (1) the evidence: the portal reads `sub_roles` to limit school admins (Sabeel-Platform `origin/main` `src/types/school.ts:221-227`, `src/lib/school/programs.ts:67-75`), and only `user/app.py:221-251` writes them; (2) the limit covers school programs only; donation and membership catalogue products are not limited by role; (3) aid requests can span programs, so reviewing aid needs an unscoped role | 07-requirements FR-11; 00 ADR-08; 02 §2, roles routes, `GET /v1/me`; 05 `role_program_scope`, ETL, OQ-D5; 06 tree; 07 T-FR-20, T-AUZ-01; 10-review-log §3 |
| P2-43 (2026-12-05) | Can one classroom have more than one class session on the same day? The design allowed one, like the old system (05 OQ-D11) | **Several per day.** [PROPOSED] details: each session records its `start_time` (America/Halifax); uniqueness becomes classroom + date + start time; the same start time twice → 409 `duplicate`. Legacy rows hold one session a day; the ETL gives them the classroom schedule's `start_time` | 02 `…/conducted-classes`; 05 `conducted_class`, ETL, OQ-D11; 07 T-FR-09; 10-review-log §3 |
| P2-44 (2026-12-05) | Should an applicant be able to withdraw their own membership application before paying? No screen or API does this today (05 OQ-D14) | **Yes, before payment.** [PROPOSED] details: `POST /v1/membership-applications/{id}/withdraw` (own application) from `submitted` or `pending_payment`; an open membership Checkout Session is expired first, and if it has already completed the call answers 409 `invalid_state`. The unused `pending_review` state is dropped: legacy `PENDING_REVIEW` rows load as `submitted`. **Reported after the answer:** the route waits on Stripe when a session is open, so the routes under the p99 < 3 s target of P2-15 become 11 (02 API-R2) | 02 §3.7, API-R2; 04 §2.3; 05 §6a, enum, ETL, OQ-D14; 07 T-FR-17, T-API-07; 10-review-log OQ-RV3, §3 |
| P2-45 (2026-12-05) | What does `student.gender = true` mean? The current portal sends true = female but marks it unverified (Sabeel-Platform `origin/main` `src/types/school.ts:374-381`) (05 OQ-D2) | **Decide it from the data in the ETL dry run.** [PROPOSED] details: the dry run counts the flag against Hafiz Boys and Hafiz Girls enrolments and takes the mapping that at least 90 % of those children agree with; the counts go to the owner before the real copy; children whose flag contradicts their Hafiz program are listed for an admin; under 90 % agreement stops the ETL. The new API takes `female` or `male`, so the portal's boolean constant goes away | 05 `student.gender`, ETL, OQ-D2; 07 T-MIG-08 |
| P2-46 (2026-12-05) | When are the old system's top-level files (per-function folders, `template.yaml`, `scripts/`, `tests/`) removed from `sabeel-v2`? (06 OQ-B4) | **Before the new code starts.** [PROPOSED] details: one commit removes them before the first scaffold commit; `main` and git history keep them for reference during the rebuild | 06 §1, OQ-B4; 09 §12 |
| P2-47 (2026-12-05) | Where does the pre-go-live load test with synthetic data run: the prod deployment before cutover, or a prod-sized staging for a day? (07 OQ-T6) | **In the prod deployment, before go-live.** [PROPOSED] details: as designed (07 T-8): synthetic data, `NOTIFICATIONS_MODE=log`, before the ETL; the synthetic rows are deleted before the first rehearsal | 07 T-8, OQ-T6 |
| P2-48 (2026-12-05) | Old aid documents sit in one folder per parent. Now that aid requests are per school year, how are old documents attached when a parent has several requests? The owner asked whether a school-year subfolder solves it (05 OQ-D7) | **School-year folders, and old files matched by upload date.** Every aid file is stored under a school-year folder; each old file goes to the latest aid request the parent made before uploading it, and files that match none go to the newest request and are listed for an admin. [PROPOSED] details: key `aid-docs/<YYYY-YYYY>/<aid id>/<document id>` (no PII), chosen by the server from the request's `start_year` when `POST /v1/financial-aid-applications/{id}/documents` issues the upload URL; the ETL uses each object's S3 upload time. **Reported with the question:** the folder alone does not place old files, because they carry no year; the database link to the request stays the record of which year a file belongs to | 01 S3 row; 02 aid documents route; 05 ETL, OQ-D7; 07 T-FR-04, T-MIG-09 |
| P2-49 (2026-12-05) | At cutover the new discount code reprices 229 live tuition subscriptions. Besides tests against the old system's results, run a read-only replay before cutover? (07 OQ-T8; 00 R-5) | **Yes, replay real data.** [PROPOSED] details: an operator-run, read-only job in the prod deployment computes each live tuition subscription's price with the new code and compares it with the price and discount Stripe charges today; every difference is listed and explained before go-live (cutover gate, 09 §12) | 00 R-5; 07 T-MIG-10, OQ-T8; 09 §12 |
| P2-50 (2026-12-05) | Must the operations runbooks (DLQ redrive, NAT switch, PITR restore, key compromise), the Security doc and the Migration doc be written and approved before payments go live? (10-review REV-14) | **Yes, before phase 4 ends.** Payments do not go live until they exist | 09 §12 phase 4; 10-review REV-14; 10-review-log §3 |
| P2-51 (2026-12-05) | If Stripe org keys cannot be limited to Sabeel's IP address (00 OQ-6, still being checked), accept "no network restriction" with compensating controls? (10-review REV-27) | **Accept with compensating controls:** restricted keys with the minimum permissions (03 §3.2), the app's Stripe-call alarms (04 §2.4), Stripe-side alerts where Stripe offers them [UNKNOWN which], and a weekly review of Stripe API activity by an admin. The single org key stays. [PROPOSED] details: the ASN 16509 fallback is dropped, as REV-27 recommended: it would admit all of AWS in the US. If org keys do take an IP policy, each key allows only the environment's NAT Elastic IP | 00 threat table, R-14; 09 §13; 10-review REV-27 |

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

From 2026-11-14: CR-1 depended on which credentials GiveWP and the WordPress membership form use (`docs/proposed/00-decisions.md` OQ-8). Decided: the WordPress membership form is retired (P2-2), and the website team checks GiveWP's connection before the first cutover rehearsal (P2-4); that check is still to be done. The no-Connect question (OQ-5) was answered on 2026-12-04 (P2-1). Phase 2 owner answers are listed in "Phase 2 owner answers (from 2026-12-04)".

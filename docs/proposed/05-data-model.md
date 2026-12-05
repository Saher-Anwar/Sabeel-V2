# 05 – Data model (target system)

Binding: [00-decisions.md](00-decisions.md) ADR-05, ADR-07, ADR-11, ADR-12 (CR-1: ADR-06, ADR-13, ADR-14). Inputs (read-only): [../current/04-data-model.md](../current/04-data-model.md) and [.dbml](../current/04-data-model.dbml) (DM-n), [03-stripe.md](03-stripe.md) DBML fragment, [02-api.md](02-api.md), [04-notifications-observability.md](04-notifications-observability.md), [07](../current/07-requirements.md), [08](../current/08-answers.md). Schema: [05-data-model.dbml](05-data-model.dbml). Everything is **[PROPOSED]**.

**Validation (2026-11-14):** `npx -y -p @dbml/cli dbml2sql docs/proposed/05-data-model.dbml --postgres` (CLI 12.0.0) parses. The SQL plus the partial indexes, view, sequence and triggers from §2 loaded into a throwaway local `postgres:18` container (18.7, bound to 127.0.0.1, removed afterwards): 58 tables, 143 FKs, 98 CHECKs. A catalog query showed every FK has a supporting index, apart from the exemptions in §5. These were all rejected: rows that crossed schools or Stripe accounts, a second active account per school, a `pk_live_` key in test mode, an application by a non-guardian, a duplicate live application, and a second live receipt for one payment. A receipt voided and then replaced for the same payment was accepted. Skills used: `aws-core:aws-database` → `rds-oss` (RDS Proxy workflow). Advisor: `database-architect` agent. It found 15 defects in the first draft (refund states, receipt reissue, cross-account customer links, the nullable `school_id` bypass, and several CHECKs that rejected valid transitions); all are fixed here.
**Re-validated 2026-11-15 (CR-2):** after adding `stripe_account.pk_verified_at`, `idempotency_key.in_flight_until` and org-level `notification_recipient` rows, `dbml2sql --postgres` parses and the generated SQL (DBML only, without the §2 hand-written objects) loads into a throwaway local `postgres:18` container: 58 tables, 143 FKs, 102 CHECK constraints (`pg_constraint`), container removed afterwards.

## Decisions

| # | Decision [PROPOSED] | Rationale (1 line) | Addresses |
|---|---|---|---|
| D-1 | One PostgreSQL 18 database, one schema `app`, 58 tables in 7 domains (§1). **No DynamoDB table is kept** (§8) | Data is relational and tiny (low thousands of rows; 317 users); no access pattern needs key-value scale | ADR-05, NFR-14, DM-21, DM-15, DM-16, DM-28, DM-29 |
| D-2 | Ids are UUIDv7, supplied by the app with `uuid.uuid7()` (06 B-14); `DEFAULT uuidv7()` is only a fallback. Legacy UUIDv4 ids are kept as they are | The API already exposes UUIDv7 (02 C-13). v7 keeps B-tree inserts ordered and ids non-enumerable. DynamoDB and RDS ids merge without a remap table, and legacy Stripe metadata ids still resolve | 02 C-13, ADR-12 |
| D-3 | Tenant = `school`. School-owned tables have `school_id NOT NULL` and `UNIQUE (id, school_id)`. Children reference parents through `(parent_id, school_id)`, Stripe-linked rows through `(stripe_account_ref, school_id)`. No RLS | The database itself rejects any row that points into another school. ADR-07 rejected RLS for now | ADR-07 b/c, NFR-30, FR-15 |
| D-4 | `stripe_account` registry: `acct_` id (unique per livemode), purpose, status, **publishable key only**. No column can hold a secret | CR-1 | NFR-29, DM-1, DM-23, STR-1 |
| D-5 | Every relationship is a FK. The default action is `RESTRICT`; `CASCADE` only for owned children with no life of their own; `SET NULL` only for optional media and the event-purge link | A delete with history returns 409 instead of orphaning rows or failing with a 500 | DM-20, DM-21 |
| D-6 | No generic soft delete. Lifecycle lives in status enums (archived, dropped, withdrawn, deactivated, voided). `app_user` is never deleted, only anonymised | Status columns already carry meaning; a `deleted_at` filter on every query is a classic source of leaks | DM-20, NFR-21 |
| D-7 | Money = `bigint` minor units in `<name>_minor` + `currency char(3)` lowercase with `CHECK (currency = 'cad')` and no default | Matches Stripe; one allow-list (STR-25) | DM-13, STR-25 |
| D-8 | Status sets = Postgres ENUM. Small open sets = `varchar` + CHECK. Admin-defined sets = rows (`role`); permission keys are code-defined | An enum is a typed contract with the Python enums; a CHECK is cheap to widen; only roles change at runtime | DM-32, DRIFT-M1 |
| D-9 | Concurrency: row locks for capacity, money and counters; status-guarded updates for transitions; optimistic `version` for user edits (§6) | Strong where money and seats are at stake, cheap elsewhere | ADR-11, DM-10, DM-12 |
| D-10 | `payment_attempt` and `stripe_subscription` subjects are typed nullable FKs plus `num_nonnulls(...) = 1` and per-kind CHECKs, not the polymorphic `subject_type`/`subject_id` of the 03 fragment | "Every relationship enforced with FKs" (Request to 03) | DM-19, DM-21 |
| D-11 | Derived numbers are computed, not stored: donation totals, donor count, category product count, poll counts | Removes the counters that drift and double-count | DM-13, DM-21, DM-12 |
| D-12 | Fresh Alembic baseline; ETL loads the legacy data into it (§7) | The legacy chain has destructive steps and drift | DM-27, DM-33, ADR-12 |
| D-13 | No RDS Proxy. SQLAlchemy pool of 1 per Lambda environment with reserved concurrency, ≤ 54 connections (§7) | Binding ADR-05 / 01 A-9; the `rds-oss` advisor's "Lambda ⇒ proxy" rule is recorded as risk R-D1 | ADR-05, ARC-4 |

## 1. Domain overview

| Domain | Table | One line |
|---|---|---|
| identity | `app_user` | One person (member, parent, donor, staff), keyed by Cognito `sub`; profile, donor address, emergency contact |
| | `role` | Admin-built role (FR-11) |
| | `role_permission` | Permission keys granted by a role |
| | `role_assignment` | User × role × scope (`school_id` NULL = org) |
| | `parent` | Parent profile (1:1 `app_user`), spouse contact |
| | `student` | Child profile (org-level, owned by guardians; NFR-15) |
| | `student_guardian` | Student ↔ parent with relationship |
| | `teacher` | Teacher at one school, created by a school-scoped Teacher grant |
| school | `school` | The tenant |
| | `program` | Offering per school and year: price, book fee, Stripe product/price |
| | `academic_term` | Fall/winter dates per program |
| | `schedule` | Time slot and ISO weekdays |
| | `classroom` | Class in a program: capacity, ages, teacher, schedule |
| | `discount` | Configurable discount rule (type + params + priority) (FR-10) |
| | `program_discount` | Discount attached to a program |
| enrolment | `student_application` | Student × program application; consent, assessment, saved card, applied discount |
| | `waitlist_entry` | Submitted application waiting for a seat |
| | `enrollment` | Student in a classroom, linked to its application |
| | `conducted_class` | A held session |
| | `attendance` | Student × session status |
| | `financial_aid_application` | Aid request and decision (% granted) |
| | `financial_aid_document` | One uploaded aid document |
| | `book_fee` | One-off fee per approved application |
| | `cancellation_request` | Parent's request to cancel tuition |
| billing | `stripe_account` | Tenant ↔ Stripe account registry (CR-1) |
| | `stripe_customer` | `cus_` per (account, user) |
| | `payment_attempt` | One Checkout / PaymentIntent / SetupIntent interaction |
| | `stripe_subscription` | Tuition, donation and membership subscription mirror (+ deferred start) |
| | `refund`, `dispute` | Mirrors of Dashboard-made refunds and of disputes |
| | `stripe_event` | Received event, dedup key = `evt_` id |
| | `outbox` | Stripe calls and domain effects; also the 202 `operation` |
| | `reconciliation_finding` | Daily reconciliation result |
| org | `category`, `partner`, `product`, `product_partner` | Donation / membership / partner catalogue |
| | `membership_application` | Membership application workflow |
| | `membership` | Current membership and member code (1:1 user) |
| | `subscription_cancellation_request` | Membership (org) cancellation by approval |
| | `donation_schedule`, `donation_schedule_item` | Scheduled donation and its dates |
| | `tax_receipt`, `tax_receipt_aggregate_item`, `receipt_counter` | CRA receipts, yearly aggregates, gap-free numbering |
| content | `announcement`, `reference_person`, `poll`, `poll_option`, `poll_vote`, `ramadan_config` | Community content (below the line) |
| ops | `idempotency_key` | API `Idempotency-Key` store (24 h) |
| | `media_object` | Every S3 object the app references (also the `upload_id`) |
| | `notification`, `notification_recipient`, `email_suppression` | Email outbox, staff lists per school or org and topic (`application_submitted`, `payment_alerts`), bounces |
| | `audit_event` | Append-only audit trail |
| | `job_run` | Once-per-day job guard |

View `operation` (outbox → `queued/running/succeeded/failed`), view `product_donation_stats`, sequence `membership_number_seq`, trigger function `touch_updated_at()`.

## 2. Conventions

| Topic | Rule |
|---|---|
| Names | snake_case, singular tables; PK `id`; FK `<table>_id`; registry ref `stripe_account_ref`; Stripe ids `stripe_<object>_id varchar(255)`, case-sensitive; `_at` timestamptz, `_on` date; constraint prefixes `pk_ uq_ ix_ ck_ fk_` through the SQLAlchemy `naming_convention` |
| Time | `timestamptz` everywhere, stored in UTC; school days are `date` values for America/Toronto. `created_at`/`updated_at NOT NULL DEFAULT now()`. `updated_at` is set by a BEFORE **UPDATE** trigger, so ETL inserts keep the legacy timestamps |
| Text | `varchar(n)` with real limits; `text` only for free prose. Emails are lower-cased with a CHECK (DM-4) |
| jsonb | Only for frozen Stripe parameters, raw event notifications, discount `params`, problem bodies, audit diffs and membership form answers. Every jsonb column has a type CHECK, and none is queried by its contents |
| Arrays | Only for a value set without referential meaning (`schedule.days_of_week`) |
| Enums | `ALTER TYPE … ADD VALUE` in its own migration step. Removing a value means a new type (expand/contract) |
| Not expressible in DBML | Partial and NULLS NOT DISTINCT unique indexes, `lower()` indexes, the views, the sequence and the triggers. They are listed in table notes and written by hand in the baseline |
| Triggers | `touch_updated_at()` (BEFORE UPDATE) and `sync_school_from_account()` (BEFORE INSERT/UPDATE on the 6 billing tables with a nullable `school_id`). The second sets `school_id` from the account and raises `23514` on a mismatch |

## 3. Tenancy and isolation (ADR-07)

| Layer | Schema element |
|---|---|
| Registry | `stripe_account`: `(stripe_account_id, livemode)` unique; CHECK `school_id` iff `purpose = school`; `pk_live_`/`pk_test_` must match `livemode`; partial unique: 1 active per school, 1 active per org purpose; `active` requires `verified_at` |
| Layer 4 | `(stripe_account_ref, school_id) → stripe_account (id, school_id)` on `program`, `student_application`, `stripe_customer`, `payment_attempt`, `stripe_subscription`, `refund`, `dispute`, `outbox`. MATCH SIMPLE skips the check when `school_id` is NULL, so the `sync_school_from_account()` trigger derives `school_id` from the account: a school-account row can never be NULL |
| Same account | Billing children reference their parents through `(…, stripe_account_ref)`: customer, product, attempt and subscription links on attempts, subscriptions, refunds, disputes, donation schedules and receipts. A school A attempt cannot use a school B customer, and a donation cannot sit on a school account |
| Beyond ADR-07 | The same pattern on every school-owned child (term, classroom, application, waitlist, enrollment, class, attendance, aid, document, book fee, cancellation, discount link, subscription). Enrollment also binds `(classroom_id, program_id)` and `(application_id, student_id, program_id)`. An application's aid must belong to the same parent; a cancellation request must come from a guardian of the enrolled student |
| RBAC scope | `role_assignment.school_id` (NULL = org); unique with NULLS NOT DISTINCT |
| Shared people | `app_user`, `parent`, `student` are org-level: a family may apply to two schools (00 OQ-9). Staff reach them only through rows of their own school (repository filter) |
| RLS | Not used (ADR-07). Revisit if OQ-9 requires staff isolation inside the database |

## 4. Deliberate non-FK references

| Column | Why there is no FK |
|---|---|
| `outbox.aggregate_type/aggregate_id` | Only builds `resource_url` for `/operations/{id}`. The real FKs are on the domain rows, and the outbox spans every aggregate |
| `notification.entity_type/entity_id` | Part of the dedupe key; the notification must survive the entity |
| `audit_event.actor_app_user_id`, `entity_*` | The trail must outlive deletes and anonymisation (NFR-24) |
| `stripe_event.related_object_id`, `reconciliation_finding.stripe_object_id` | Stripe ids, not local rows |

## 5. Query patterns → indexes

Each FK has an index led by its non-`school_id` column. Exempt (enforced, deliberately unindexed): actor columns `*_by` → `app_user` (never deleted), `*_media_id` → `media_object` (the cleanup job deletes only unreferenced rows), `school_id`-only FKs, and `tax_year` → `receipt_counter`. CI runs the catalog query from the validation step and fails on any new unindexed FK (DM-18).

| Pattern (route or job) | Index |
|---|---|
| JIT identity on every request (`sub`), first sign-in fallback by email | `app_user.cognito_sub` UNIQUE, `app_user.email` UNIQUE |
| Permission check on every request | `uq_role_assignment (app_user_id, role_id, school_id)`; `role_permission` PK |
| `/admin/users?role_id` | `ix_role_assignment_role` |
| `/admin/users?q` | none: a sequential scan of about 350 rows (add `pg_trgm` at 10k) |
| School lists `/schools/{id}/…` ordered `created_at DESC, id DESC` with `status` filter | `(school_id, status, created_at)` on application, aid, book fee, cancellation, waitlist; `(school_id, created_at)` on terms, schedules, classrooms, enrollments |
| Parent-owned lists (`/v1/student-applications`, `/financial-aid-applications`, `/cancellation-requests`) | `(parent_id, created_at)` |
| `/v1/students` (own children) | `ix_student_guardian_parent` |
| `/v1/attendance?student_id&from&to` | `ix_attendance_student` + `uq_conducted_class_day` |
| Teacher sees own classrooms (FR-12) | `ix_classroom_teacher`, `ix_classroom_substitute`; teacher discount `ix_teacher_app_user` |
| Capacity check on enrol, place, move | `ix_enrollment_classroom_status` (under the classroom lock) |
| Placement FIFO | `ix_waitlist_program_fifo (program_id, status, created_at)` |
| Sibling-tier ranking | `ix_application_parent_status` |
| One live application / enrollment / book fee per student × program | `uq_application_live`, `uq_enrollment_live`, `uq_book_fee_student_program` |
| Stripe event handler lookup by account + object | `uq_attempt_cs/pi/seti`, `uq_subscription_stripe_id`, `uq_refund_stripe_id`, `uq_dispute_stripe_id`, `uq_stripe_customer_id`, `ix_stripe_event_object` |
| Event sweeper and `/admin/stripe-events?status` | `ix_stripe_event_status (status, received_at)` |
| Outbox sweeper, `paused` on deactivation | `ix_outbox_due` (partial), `ix_outbox_account_status` |
| Notification sweeper, admin failed list | `ix_notification_status` |
| Tuition scanner (deferred starts) | `ix_subscription_scheduled` (partial `status = scheduled`) |
| Donation scheduler | `ix_schedule_item_due` (partial `status = pending`) |
| Reconciliation: non-terminal rows | `ix_attempt_status (status, updated_at)` |
| `/payment-statuses`, `/pending-subscriptions` | `ix_subscription_school_status` |
| Own subscriptions, payments, receipts | `ix_stripe_customer_app_user` → `ix_subscription_customer`; `ix_attempt_payer`; `ix_receipt_user_year` |
| Public product list, by category | `ix_product_list (status, type, created_at)`, `ix_product_category` |
| Announcements visible now; polls by status; poll open/close jobs | `ix_announcement_visible`, `ix_poll_list`, `ix_poll_due_open/close` |
| Own votes, one vote per poll | `ix_poll_vote_user`, PK `(poll_id, app_user_id)` |
| Membership review queue, one open application | `ix_membership_application_status`, `uq_membership_application_open` |
| Idempotency lookup and 24 h purge | `uq_idempotency_scope`, `ix_idempotency_expiry` |
| Audit list by entity, school, actor | `ix_audit_entity`, `ix_audit_school`, `ix_audit_actor` |

## 6. Concurrency rules

Isolation level READ COMMITTED; one retry on `40001`/`40P01` (01 #9). `lock_timeout` 5 s.

| Case | Mechanism |
|---|---|
| Classroom capacity (enrol, place, move) | `SELECT … FROM classroom WHERE id = :id FOR NO KEY UPDATE` (does not block FK checks from session inserts), count live enrollments, then insert or update (DM-10). A move locks both classrooms in id order to avoid deadlocks |
| Workflow transitions (approve, reject, deny, submit, withdraw, cancel, mark-paid, exempt, membership approve) | `UPDATE … SET status = :new, version = version + 1 WHERE id = :id AND status = :expected`; 0 rows → 409 `invalid_state` |
| Money subject (book fee, schedule item, product + payer) | `FOR UPDATE` on the subject row plus the partial unique "live attempt" index; for a book fee and a schedule item `succeeded` counts as live, so a paid item cannot be charged twice (STR-22, 03 §5) |
| Stripe mirrors `apply()` | `FOR UPDATE` on the mirror row; `pg_advisory_xact_lock(hashtextextended(account_ref ‖ object_id, 0))` when no row exists yet (03 §6) |
| Event, outbox, notification claim | Status-guarded `UPDATE … RETURNING`; sweepers use `FOR UPDATE SKIP LOCKED` |
| Discount recompute for a family (sibling tiers) | `FOR UPDATE` on the `parent` row, so two approvals for one family serialise |
| Attendance replace | `FOR UPDATE` on `conducted_class`, then delete and insert the set |
| Receipt numbers | `UPDATE receipt_counter SET last_number = last_number + 1 WHERE tax_year = :y RETURNING` (row lock, gap-free) |
| Member code | `nextval('membership_number_seq')` (gaps allowed; replaces the Scan COUNT, DM-7) |
| Registry verify and deactivate | `FOR UPDATE` on `stripe_account` + status guard |
| Idempotency key | `INSERT … ON CONFLICT DO NOTHING`; an `in_flight` hit → 409 |
| User edits (PATCH/PUT with `If-Match`) | Optimistic `version` (SQLAlchemy `version_id_col`) → 412 on mismatch |

Worker and event writes to a versioned row also bump `version`, so a client may get a 412 after a background change. It re-reads and retries; this is accepted. `version` columns exist on every table a user edits or a state machine moves: app_user, role, parent, student, school, program, academic_term, schedule, classroom, discount, student_application, waitlist_entry, enrollment, conducted_class, financial_aid_application, book_fee, cancellation_request, stripe_account, payment_attempt, stripe_subscription, category, partner, product, membership_application, membership, subscription_cancellation_request, donation_schedule, donation_schedule_item, announcement, reference_person, poll, ramadan_config. Append-only or claim-based tables have none.

## 6a. Workflow state machines (non-Stripe)

The Stripe machines (attempt, subscription, refund, dispute, account connection) are in 03 §4. These are the allowed transitions for the other status enums; anything not drawn is rejected with 409 `invalid_state` (02 C-7a) and changes nothing. They are the oracle for 07 T-SM-07 and T-SM-08, so they keep the Mermaid `A --> B: trigger` form. Each transition is a status-guarded `UPDATE` (§6).

**`student_application.status`** (withdraw is allowed only before approval; after it, the parent files a cancellation request)

```mermaid
stateDiagram-v2
    [*] --> created: parent creates
    created --> submitted: submit (consent, card verified)
    created --> withdrawn: withdraw
    submitted --> withdrawn: withdraw
    submitted --> approved: approve (school.enrolment)
    submitted --> rejected: reject (school.enrolment)
    approved --> cancelled: cancellation request approved or admin cancel-subscription
    withdrawn --> [*]
    rejected --> [*]
    cancelled --> [*]
```

**`waitlist_entry.status`**

```mermaid
stateDiagram-v2
    [*] --> waiting: application submitted
    waiting --> placed: placement op or staff place
    placed --> waiting: staff reset (pending enrollment deleted)
    waiting --> cancelled: staff cancel, or application withdrawn or rejected
    placed --> cancelled: application withdrawn, rejected or cancelled
    placed --> [*]: application approved
    cancelled --> [*]
```

**`enrollment.status`** (a move keeps the status; reset and DELETE remove a `pending_confirmation` row instead of moving it)

```mermaid
stateDiagram-v2
    [*] --> pending_confirmation: placement, staff place or manual enrollment
    pending_confirmation --> active: application approved
    pending_confirmation --> dropped: application withdrawn or rejected
    active --> dropped: cancellation approved or admin cancel-subscription
    active --> completed: program year ended
    dropped --> [*]
    completed --> [*]
```

**`book_fee.status`** (created at approval; refunds and disputes are Dashboard-made and mirrored, 03 F-17, F-18, F-22)

```mermaid
stateDiagram-v2
    [*] --> pending: application approved, fee due
    [*] --> exempt: approved with an exemption
    pending --> paid: payment succeeded or staff mark-paid
    pending --> payment_failed: off-session charge failed
    payment_failed --> paid: pay-now Checkout succeeded or staff mark-paid
    pending --> exempt: staff exempt
    payment_failed --> exempt: staff exempt
    pending --> void: application withdrawn or cancelled before payment
    payment_failed --> void: application withdrawn or cancelled before payment
    paid --> partially_refunded: partial refund
    paid --> refunded: full refund
    partially_refunded --> refunded: remaining amount refunded
    paid --> disputed_lost: dispute lost
    partially_refunded --> disputed_lost: dispute lost
    exempt --> [*]
    void --> [*]
    refunded --> [*]
    disputed_lost --> [*]
```

**`financial_aid_application.status`** (PATCH and DELETE only while `submitted`)

```mermaid
stateDiagram-v2
    [*] --> submitted: parent applies
    submitted --> approved: approve with a discount percent (school.aid)
    submitted --> denied: deny (school.aid)
    approved --> [*]
    denied --> [*]
```

**`cancellation_request.status` and `subscription_cancellation_request.status`** (enum `request_status`; at most one `pending` per enrollment or subscription)

```mermaid
stateDiagram-v2
    [*] --> pending: parent or member asks
    pending --> approved: approve (Stripe cancel through the outbox)
    pending --> denied: deny
    approved --> [*]
    denied --> [*]
```

**`membership_application.status`** (`active` is set only by the Stripe event handler, API-4)

```mermaid
stateDiagram-v2
    [*] --> submitted: applicant applies
    [*] --> pending_review: legacy PENDING_REVIEW rows (ETL only)
    submitted --> pending_payment: approve (membership.review)
    pending_review --> pending_payment: approve (membership.review)
    submitted --> rejected: reject
    pending_review --> rejected: reject
    pending_payment --> rejected: reject before payment
    pending_payment --> active: membership subscription paid (event)
    submitted --> withdrawn: applicant withdraws (no route yet, OQ-D14)
    active --> [*]
    rejected --> [*]
    withdrawn --> [*]
```

**`membership.status`** (set only by the Stripe event handler; re-joining creates a new row)

```mermaid
stateDiagram-v2
    [*] --> active: membership subscription active
    active --> past_due: renewal payment failed
    past_due --> active: renewal paid
    active --> ended: subscription canceled or unpaid
    past_due --> ended: retries exhausted
    ended --> [*]
```

**`donation_schedule.status` and `donation_schedule_item.status`**

```mermaid
stateDiagram-v2
    [*] --> active: donor schedules dates
    active --> cancelled: donor cancels (pending items cancelled)
    active --> completed: last item processed
    cancelled --> [*]
    completed --> [*]
```

```mermaid
stateDiagram-v2
    [*] --> pending: date scheduled
    pending --> processing: scheduled-donations job creates the attempt
    processing --> succeeded: PaymentIntent succeeded
    processing --> failed: off-session charge failed
    pending --> cancelled: schedule cancelled
    succeeded --> [*]
    failed --> [*]
    cancelled --> [*]
```

## 7. Audit, retention, connections, backups, migrations

| Topic | Decision |
|---|---|
| Audit | `audit_event` (04 §2.5) is written in the same transaction as the action. Runtime roles have `INSERT, SELECT` only. History lives in it plus the decision columns (`decided_by/at`, `settled_by`, `granted_by`); no shadow history tables |
| Retention (`housekeeping` job, daily, 01 §4) | `idempotency_key` 24 h · `stripe_event` 13 months · `media_object` `pending_upload` 1 day · `notification` and `job_run` 400 days (OQ-D8) · money rows, receipts and audit never |
| DB roles (01 A-6) | `app_owner` NOLOGIN owns schema `app`. `app_migrator` (DDL, `SET ROLE app_owner`). `app_api`, `app_worker`, `app_jobs`: DML on app tables, `INSERT, SELECT` on `audit_event`, no `TRUNCATE`, no DDL. All IAM-authenticated. `search_path` and timeouts are set with `ALTER ROLE` (statement_timeout api 10 s, worker 30 s, jobs 120 s; `idle_in_transaction_session_timeout` 30 s), never by `SET` per request |
| Connections | No RDS Proxy (ADR-05). Pool `pool_size=1, max_overflow=0, pool_pre_ping=True, pool_recycle=600 s`. A fresh IAM token is used for each new connection (tokens are needed only at connect). The SnapStart restore hook calls `engine.dispose()`. Reserved concurrency api 40 + worker 10 + jobs 3 + migrate 1 = **54**. RDS default `max_connections = LEAST(DBInstanceClassMemory/9531392, 5000)` [CONFIRMED, RDS quotas page]: below 225 on t4g.small and below 113 on t4g.micro, because `DBInstanceClassMemory` is smaller than the nominal 2 GiB / 1 GiB [INFERRED from the same page]. Alarm at > 50 (04 §2.4 `rds-pressure`) |
| Backups | Automated backups with 14-day PITR (RPO ≈ 5 min), cross-Region backup copy to ca-west-1 (01 A-13), deletion protection, final snapshot, Terraform `prevent_destroy`. Quarterly drill: PITR to a new instance, run `alembic check` and the row-count script (NFR-13) |
| Migrations | New repo `migrations/`: one revision `0001_baseline` built from the SQLAlchemy 2 models plus hand-written partial indexes, view, sequence, trigger and grants. The 24 legacy revisions are not replayed. CI: Testcontainers PG 18 → `upgrade head` → `alembic check` must be empty (DM-27) → FK-index query. Forward-only (no `downgrade` in prod, DM-33); expand → deploy → contract over two releases so that an alias rollback still works (01 A-16). Run only by the `migrate` Lambda as `app_migrator` |
| ETL (ADR-12) | A one-off package loads legacy data into the baseline (§9), then gates: 0 secret patterns (03 §3.5), 0 mixed-case or duplicate emails, 0 duplicate phones, row counts per table, and every FK and CHECK valid (constraints are never disabled). The `updated_at` trigger is UPDATE-only, so inserts keep legacy timestamps |

## 8. DynamoDB tables: where the data lives now

No DynamoDB table is kept: ADR-05 says "No DynamoDB", and no table in the 04 §5 access patterns needs anything beyond Postgres at ≤ 317 items (DM-21).

| `prod-` table (items¹) | Now | Notes |
|---|---|---|
| users (317) | `app_user`, `role_assignment`, `teacher`, `membership`, `student` + `student_guardian`, `media_object` | Split by concern; `dependants` migrated once (Q-9) |
| membership-applications (68) | `membership_application` | Stream → `notification` row |
| cancellation-requests (3) | `subscription_cancellation_request` | |
| subscriptions (48) | `stripe_subscription` | Rebuilt from Stripe (03 R-3) |
| customer-stripe-accounts (277) | `stripe_customer` | |
| payment-accounts (3) | `stripe_account` | **Only `acct_` + `pk_`; the 5 KMS key fields are never read** |
| products (2) | `product`, `product_partner`; stats → view | |
| categories (1) | `category` | Counter dropped |
| partners (0) | `partner` | |
| references (13) | `reference_person`, `media_object` | |
| polls (0), votes (0) | `poll`, `poll_option`, `poll_vote` | |
| announcements (0) | `announcement` | |
| donation-schedules (0) | `donation_schedule`, `donation_schedule_item` | |
| ramadan-config (0) | `ramadan_config` | |
| tax-receipts (2) | `tax_receipt`, `receipt_counter` | |

¹ `ItemCount` from 04 §3 (2026-11-11); recount at the freeze.

## 9. Old → new data mapping

Applies at the big-bang cutover (ADR-12). "Rebuild" = recreated from Stripe objects (03 R-3/R-4), with the legacy row used only to find local links.

| Old store.table/attribute | New table.column | Transform | Notes |
|---|---|---|---|
| — (legacy has no school entity) | `school` | 1 row; name from the owner | OQ-D1. Every legacy RDS row gets this `school_id` |
| RDS.*.`*_id` (uuid PKs) | same `id` | kept | D-2 |
| RDS.program.type / weekend_days | program.type / weekend_day | lower-case | |
| RDS.program.price_in_cents / book_fee_in_cents | program.price_minor / book_fee_minor; currency = `cad` | int → bigint | |
| RDS.program.stripe_price_id; RDS.school_system_settings.setting_value (`prod_` per type) | program.stripe_price_id, stripe_product_id, stripe_account_ref = schools account, stripe_sync_status = synced | by program type | Other setting keys: OQ-D10. `school_system_settings` is dropped |
| — | program.status | `active` if end_year ≥ current school year, else `archived` | [INFERRED] |
| RDS.academic_term.* | academic_term.* (+ school_id) | term_type lower-case | |
| RDS.schedule.days_of_week (free text) | schedule.days_of_week smallint[] | parse day names → ISO numbers | Rows that fail to parse go to the ETL report |
| RDS.teacher.email / joined_at / is_active | teacher.app_user_id / joined_on / is_active | email → `app_user` by `lower(email)`; timestamp → Toronto date | |
| RDS.parent.email | parent.app_user_id | by `lower(email)` | |
| RDS.parent.spouse_* | parent.spouse_* | phone → E.164 | |
| RDS.student.* | student.* | gender: bool → enum (OQ-D2); profile_pic_url → `media_object` (copy object) | |
| RDS.student_parent.relationship_type | student_guardian.relationship | kept | |
| RDS.classroom.* | classroom.* | teacher ids kept | |
| RDS.enrollment.* | enrollment.* | status lower-case; `application_id` = the application with the same (student, program) | Ambiguous matches go to the report (DM-19) |
| RDS.conducted_classes.class_date (timestamp, no tz) | conducted_class.class_date | read as UTC → Toronto date | [INFERRED UTC] OQ-D6 |
| RDS.conducted_classes.homework_s3_url | conducted_class.homework_media_id | copy object → `media_object` | |
| RDS.attendance.* | attendance.* (+ school_id) | status lower-case | |
| RDS.financial_aid_application.* | financial_aid_application.* | REJECTED → `denied` | |
| RDS.financial_aid_application.s3_folder_url (by email) | financial_aid_document + media_object | one row per object; attached to the parent's latest application | OQ-D7 |
| RDS.student_application.* | student_application.* | timestamps read as UTC; `consented_at` = submitted_at (or created_at) when consented; `payment_method_validated` → `payment_method_verified_at` = submitted_at; `book_fee_exempt` + `…_manually_set` → `book_fee_exemption` (manual > automatic > none); `assessment_taker_teacher_id` → `assessment_teacher_id`; `discount_percent_applied` kept, `applied_discount_id` derived by the financial_service rule | Q-11 |
| RDS.waitlist_entry.* | waitlist_entry.* | student_id dropped (comes from the application) | |
| RDS.book_fee.* (amount, status) | book_fee.* | status lower-case; `application_id` by (student, program); `settled_at` = updated_at for PAID/EXEMPT | Refund and dispute states come from the rebuilt Stripe data |
| RDS.book_fee.stripe_checkout_session_id / stripe_payment_intent_id / last_payment_failure_reason | payment_attempt (kind `book_fee_checkout` / `book_fee_offsession`) | Rebuild | |
| RDS.subscription.* | stripe_subscription (kind `tuition`) | Rebuild; enrollment from the legacy row | `billing_cycle`, `last/next_payment_date` come from Stripe |
| RDS.pending_subscription.* | stripe_subscription (status `scheduled`, start_on) | start_on = the program's fall term start | 03 U-8 |
| RDS.cancellation_request.processed_by (email) | cancellation_request.decided_by | email → app_user.id | |
| RDS.cancellation_request.enrollment_id | cancellation_request.student_id | from the enrollment | Requester must be a guardian, otherwise ETL report |
| RDS.alembic_version | — | not migrated | D-12 |
| DDB.users.email | app_user.email | lower-case; `cognito_sub` NULL until first sign-in | DM-4 |
| DDB.users.phone_number | app_user.phone_e164 | `""` → NULL; E.164 | DM-8 |
| DDB.users.first/last_name, address_*, city, province, postal_code, country, date_of_birth, gender, occupation, emergency_contact_* | app_user.* | kept | |
| DDB.users.profile_picture (base64) | app_user.avatar_media_id | decode → S3 → `media_object` | DM-30 |
| DDB.users.role[] | role_assignment | Admin, Committee → org scope; SchoolAdmin, Accounting, Teacher → the school (Teacher also creates `teacher`); `User` → no row (any signed-in user) | |
| DDB.users.sub_roles | — | dropped after the owner confirms | OQ-D5 |
| DDB.users.membership_type/status/start/end, sabeel_membership_id | membership.* | status `none` → no row; `canceled` → `ended`; code kept | Linked to the rebuilt membership subscription. One current row per user (partial unique); re-joining adds a row |
| DDB.users.dependants | student + student_guardian | migrated once; skipped when (guardian, first, last, dob) already exists | Q-9, OQ-D4 |
| DDB.membership-applications.* | membership_application.* | email → user; application_date → submitted_at; status lower-case; COMPLETE → `active`; reference1/2 → reference_answers; dependants → dependant_answers; name copies dropped | OQ-D9 |
| DDB.cancellation-requests.* | subscription_cancellation_request.* | email → user; subscription_id → stripe_subscription; processed_by email → decided_by | `account_name = schools` rows → ETL report (DM-25) |
| DDB.subscriptions.* | stripe_subscription | Rebuild; email → customer → user | |
| DDB.customer-stripe-accounts.(email, account_name, customer_id) | stripe_customer.(app_user_id, stripe_account_ref, stripe_customer_id) | account_name → registry row by purpose (`schools` → school account, `programs` → membership) | |
| DDB.customer-stripe-accounts.previous_customer_ids | — | dropped; Stripe keeps the history | |
| DDB.payment-accounts.account_name | stripe_account.purpose (+ school_id) | `donations`, `programs` → `membership`, `schools` → `school` | |
| DDB.payment-accounts.secret_live_key, secret_test_key, public_live_key, public_test_key, webhook_secret | **— (dropped, never read)** | `acct_` from 03 §1 and `pk_` from the Dashboard are seeded instead | CR-1, NFR-29. Items deleted after the 24 h window (ADR-06 e) |
| DDB.products.* | product.* | `stripe` → `donation`; `inactive` → `archived`; default_price_id → stripe_price_id; price_in_cents → price_minor; goal → goal_minor; category name → category_id; account_name → registry | |
| DDB.products.partner_ids[] | product_partner | one row each | |
| DDB.products.total_raised, donor_count, highest_donation | — | dropped; view `product_donation_stats` | DM-13 |
| DDB.categories.name / banner_image_key / product_count | category.name / banner_media_id / — | counter dropped | DM-21 |
| DDB.partners.id (`partner_<uuid>`) | partner.id | prefix stripped | |
| DDB.references.* | reference_person.* | base64 photo → media_object | |
| DDB.polls / votes / announcements / donation-schedules / ramadan-config | poll, poll_option, poll_vote / announcement / donation_schedule(+_item) / ramadan_config | 0 items today: schema only | Recount at freeze |
| DDB.tax-receipts.* | tax_receipt.* | receipt_number kept; payment_intent_id → payment_attempt (rebuilt); donor_name/address kept as the legal snapshot; `receipt_counter` seeded per year | DM-14 |

## 10. DATA issue resolution (04 §8)

| DM | Sev | Resolution | Where |
|---|---|---|---|
| DM-1 | Critical | No key column exists; registry holds `acct_` + `pk_` only; routes removed | §8, `stripe_account`; 02 §4.1 |
| DM-2 | Critical | State + outbox commit first; Stripe is called after commit | `outbox`, `payment_attempt`; 03 §5 |
| DM-3 | High | Deterministic idempotency keys (unique) on attempts, subscriptions, outbox; `scheduled` row replaces `pending_subscription` | `uq_subscription_live_enrollment` |
| DM-4 | High | Identity = Cognito `sub`; email lower-cased with a CHECK and unique; no email joins | `app_user` |
| DM-5 | High | One subscription mirror; `customer.subscription.deleted` and invoice events handled | `stripe_subscription`; 03 §10 |
| DM-6 | Critical | Membership subscriptions mirrored like any other; membership state in its own table | `membership` |
| DM-7 | High | Sequence + unique `membership_code` | `membership_number_seq` |
| DM-8 | High | No index-key sentinels; `""` → NULL with a partial unique | `uq_app_user_phone` |
| DM-9 | High | Customer mapping unique per (account, user), written only by the server; votes keyed by token user | `stripe_customer`, `poll_vote` |
| DM-10 | High | Classroom row lock + count | §6 |
| DM-11 | High | One store; outbox for Stripe effects | D-1, `outbox` |
| DM-12 | Medium | Embedded lists became rows (options, votes, schedule items, roles) | `poll_vote`, `donation_schedule_item`, `role_assignment` |
| DM-13 | Medium | Totals computed from attempts minus refunds; event dedup | `product_donation_stats`, `stripe_event` |
| DM-14 | Medium | One issued receipt per attempt or invoice (partial unique); void + replacement keeps the history | `uq_receipt_attempt`, `uq_receipt_invoice` |
| DM-15, DM-16 | Medium | SQL with indexes and keyset pagination; no 1 MB truncation | §5 |
| DM-17 | Medium | Set-based queries; sibling ranking uses one indexed query | `ix_application_parent_status` |
| DM-18 | Medium | Every FK indexed (CI check) | §5 |
| DM-19 | Medium | Explicit `application_id` FKs on enrollment, book fee, waitlist | composite FKs |
| DM-20 | Medium | RESTRICT → 409; CASCADE only for owned children | D-5 |
| DM-21 | Medium | Relational data with FKs; counters removed | D-1, D-11 |
| DM-22 | Medium | Categories keyed by id; banner is a media FK (route dropped per Q-15) | `category` |
| DM-23 | Medium | No test/live key columns; mode = environment, checked by the adapter | `stripe_account`; 03 §3.1 |
| DM-24 | Medium | A price change creates a new Price through the outbox; `stripe_sync_status` | `program` |
| DM-25 | Medium | Tuition and org cancellations are separate tables bound to their own subscription | `cancellation_request`, `subscription_cancellation_request` |
| DM-26 | High | IAM DB auth, managed master secret; no password anywhere | §7; 01 A-6 |
| DM-27 | Medium | One model source; `alembic check` gate | §7 |
| DM-28 | High | No DynamoDB; RDS PITR 14 d + cross-Region copy | §7, §8 |
| DM-29 | Low | Moot (no GSIs) | D-1 |
| DM-30 | Low | Photos in S3 via `media_object`; no PII snapshots in votes | `media_object` |
| DM-31 | Low | Enums, `timestamptz`, one casing | D-8, §2 |
| DM-32 | Low | Enums and CHECKs on every status | D-8 |
| DM-33 | Low | Fresh baseline, forward-only | §7 |
| DM-34 | Low | Unused GSIs gone; announcement expiry enforced by query | `ix_announcement_visible` |
| DM-35 | Medium | Permissions and scope in RBAC tables | `role_assignment`; 02 §2 |

All Critical and High DM issues are resolved; none is accepted.

## Alternatives rejected

- **bigint identity ids:** enumerable in URLs, and the API already fixed on UUIDs.
- **UUIDv4:** random inserts scatter the B-tree; v7 is native in PG 18.
- **Row-Level Security:** rejected by ADR-07; composite FKs block cross-school writes without a per-transaction `SET`.
- **A schema or database per school:** N migrations or N instances (ADR-07).
- **Keeping any DynamoDB table:** no pattern needs it, and two stores were the root of DM-4, DM-11 and DM-21.
- **Polymorphic `subject_type`/`subject_id`:** no FK, so a payment could point at nothing.
- **Generic `deleted_at`:** every query must remember the filter, and status already says it.
- **Lookup tables for every status:** a join per read and no type safety; enums map 1:1 to the Python enums.
- **Shadow history tables per entity:** `audit_event` plus the decision columns cover NFR-24 at this size.
- **RDS Proxy:** ADR-05 (+$23/mo); the connection cap is enforced by reserved concurrency instead.
- **Storing counters (totals, donor count, product count):** they drift (DM-13, DM-21).

## Risks

| ID | Risk | Mitigation |
|---|---|---|
| R-D1 | The `rds-oss` proxy advisor rates Lambda callers as "Recommended" for RDS Proxy; without it, a concurrency raise or a stuck pool can exhaust connections | Hard cap 54 via reserved concurrency; `DatabaseConnections > 50` alarm; Proxy is the fallback (ADR-05) |
| R-D2 | Legacy data breaks new constraints (duplicate phones, ambiguous student × program matches, unparseable schedules) | ETL dry-runs on the prod copy (ADR-12); a report per failed row; fix the source before cutover, never relax a constraint |
| R-D3 | Composite FKs make moving a row between schools impossible | Intended (NFR-30); a school move is a new row |
| R-D4 | Removing an enum value needs a type swap | Expand/contract migration; values are rarely removed |
| R-D5 | `discount.params` and other jsonb columns are validated only by Pydantic | Type CHECK in the DB; one Pydantic model per discount type; golden tests (00 R-5) |
| R-D6 | No RLS: a missing repository filter could leak another school's rows on reads | ADR-07 layer 6 cross-school suite; revisit after 00 OQ-9 |
| R-D7 | `sync_school_from_account()` is logic in a trigger, hidden from the ORM | One function, covered by the constraint test suite; documented in the model docstrings |

## Open Questions

| # | Question | Decides |
|---|---|---|
| OQ-D1 | What is the legacy school's name? Is there exactly one school today? [INFERRED yes: one `schools` account] | `school` seed |
| OQ-D2 | What does `student.gender = true` mean? | ETL enum mapping |
| OQ-D3 | May a family or a student belong to two schools (00 OQ-9)? If staff must not see a student's other-school history, reads need extra filters or RLS | §3, R-D6 |
| OQ-D4 | What is the element shape of `users.dependants` (35 items)? | ETL into `student` |
| OQ-D5 | What are `users.sub_roles` used for? | Dropped vs mapped to roles |
| OQ-D6 | Are legacy naive timestamps (`class_date`, `created_at`, `submitted_at`, `joined_at`) UTC? | ETL conversion |
| OQ-D7 | Aid documents sit in one folder per parent email: which application owns them when a parent has several? | `financial_aid_document` mapping |
| OQ-D8 | Retention for notifications and job runs (proposed 400 days), and for tax receipts (CRA: at least 6 years?) and audit (04 OQ-O5) | §7 purge jobs |
| OQ-D9 | Legacy membership status `COMPLETE`: same as `active`? | ETL mapping |
| OQ-D10 | Which other keys exist in `school_system_settings`? | Mapping or drop |
| OQ-D11 | Can a classroom hold two sessions on one day? `uq_conducted_class_day` assumes not | Constraint |
| OQ-D12 | Are discounts also defined at org level (02 OQ-4)? The schema has school-level discounts only | `discount.school_id` nullability |
| OQ-D13 | Is a financial aid grant valid for one school year? The legacy row has no year or program, so a grant could be reused the next year | Add `start_year` to `financial_aid_application` |
| OQ-D14 | Should applicants withdraw a membership application, and is `pending_review` still a separate step? No API route enters either today (§6a) | A `withdraw` route in 02, or dropping both enum values |

## Requests to other docs

Status after the 2026-11-15 review ([10-review-log.md](10-review-log.md)).

| Doc | Request | Status |
|---|---|---|
| 00-decisions | None that deviate. Note: D-3 extends the ADR-07 layer-4 composite FK to every school-owned child (stricter, same intent) | Accepted (stricter, same intent) |
| 03-stripe | (a) Accept typed subject FKs + `num_nonnulls` in place of `subject_type`/`subject_id`; `uq_live_attempt` becomes 3 partial indexes (D-10). (b) `stripe_subscription` gains `kind`, `applied_discount_id`, `discount_percent`, `stripe_coupon_id`; the setup subject for U-3 is `donation_schedule`. (c) `outbox.kind` is `stripe_call` or `domain` only; emails and staff alerts are `notification` rows (04 N-1), so §8 `email`/`notify_staff` move there. (d) Org cancellations are stored as `subscription_cancellation_request`. (e) `book_fee_status` includes `partially_refunded`, `refunded`, `disputed_lost` (F-17/18/22) and `void`; receipts are unique per payment only while `issued`, so F-17 void + replacement works | All accepted; 03 §8, F-02, F-16 and its Requests updated, and its DBML fragment removed (this DBML is the only schema) |
| 02-api | (a) DB `_minor` + lowercase `currency` ↔ API `_cents` + `CAD`, mapped in Pydantic. (b) Add `notifications.manage` (04 N-6) and `audit.read` to the permission list. (c) `register_both_days` creates two applications in one transaction; the paired program is found through `uq_program_offering`. (d) OQ-D3 and OQ-D12 affect `/me/parent-profile` and discounts | (a)–(c) done in 02 C-13, §2, §3.6; (d) stays open (02 OQ-3, OQ-4) |
| 01-architecture | (a) No `task` table: placement and account verification are outbox `domain` rows; emails are `notification` rows (A-1 `tasks` queue → 04 `notifications`). (b) Role grants and `ALTER ROLE` timeouts as in §7. (c) `job_run (job, run_date)` and `outbox.enqueued_at` exist as requested | Accepted; 01 A-1, §4 – §6 updated |
| 04-notifications | `notification`, `notification_recipient` (topic `application_submitted`), `email_suppression`, `audit_event` are as requested; retention OQ-D8 | Done; `payment_alerts` topic and org-level lists added (04 N-6) |
| Security | `medical_notes` and aid documents: KMS at rest (01 A-10), never logged; INSERT-only audit grant; anonymisation procedure for `app_user` | KMS in 01 §8.3; the rest carried in the 10-review-log hand-off register (no Security doc yet) |
| Migration (ADR-12) | Use §9 and the §7 ETL gates; resolve OQ-D1, OQ-D2, OQ-D4–D7, OQ-D9, OQ-D10 before the first rehearsal | Open: no Migration doc yet; carried in the 10-review-log hand-off register |
| Testing | Constraint tests (cross-school, live-uniqueness, CHECKs) on Testcontainers PG 18; the FK-index catalog query; a concurrency test for capacity and double-submit | Done in 07 T-MIG-02/03, T-TEN-04, T-CON-01/03 |
| 06, 07 (received) | 06: takeover time for `in_flight` keys, app-supplied ids, per-role grants. 07: transition diagrams for the non-Stripe aggregates; constraints in one parseable place | Done: `idempotency_key.in_flight_until`, DBML header note, §7 grants, §6a diagrams; the DBML is the constraint list |

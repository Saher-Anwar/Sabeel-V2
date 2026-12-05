# 04 — Data Model (As-Is)

Environment: **prod** (`samconfig.toml` `[prod.deploy.parameters]` → stack `Membership-Module-Prod-Env`, `us-east-1`). The CLAUDE.md placeholder `[<ENV_NAME>]` was unfilled, and the user chose prod on 2026-11-11.
Companion files: [04-data-model.dbml](04-data-model.dbml) (dbdiagram.io) and [../inputs/rds_schema.sql](../inputs/rds_schema.sql).

> **RDS: schema as defined by migrations; not verified against production by a direct read.** No connection was made to the prod DB. The owner states prod is at the head revision `0024_book_fee_exempt_manual`, so it matches `rds_schema.sql` [OWNER-CONFIRMED, [08](08-answers.md) Q-6], and that the migrations ran while the tables were empty (prod DB created 2026-08-19) [OWNER-CONFIRMED, 08 Q-8; creation date CONFIRMED, 08 R-16].
>
> Labels: [CONFIRMED] · [INFERRED] · [OWNER-CONFIRMED] (owner answer in 08) · [UNKNOWN].

## 1. Sources and method

| Source | How it was obtained |
|---|---|
| Stack resources | `cloudformation ListStackResources` (301 resources, paginated) |
| RDS instance | `rds DescribeDBInstances` → `membership-module-prod-env-dbinstance-okas43b0gvto` |
| DynamoDB tables | `dynamodb ListTables`, `DescribeTable`, `DescribeTimeToLive`, `DescribeContinuousBackups` for all 16 `prod-*` tables. No items were read |
| RDS schema | Local throwaway `postgres:16.4` container bound to `127.0.0.1:55432`. DB URL comes only from `DB_*` env vars (`school_system/db_migrations/alembic/env.py:20-26`; `alembic.ini` `sqlalchemy.url` is empty). Env vars were set to localhost, and the host was printed and asserted before running. Then `alembic upgrade head`, then `pg_dump --schema-only --no-owner --no-privileges` → `docs/inputs/rds_schema.sql`. The container was removed afterwards (`docker rm -f`) |
| Model drift | `alembic.autogenerate.compare_metadata(SQLModel.metadata)` against the migrated local DB (sqlmodel 0.0.49, SQLAlchemy 2.1.8; the layer's `requirements.txt` is unpinned). The deployed layer holds the latest sqlmodel release at its build date [OWNER-CONFIRMED, 08 Q-10]; prod functions use `prod-school-models-layer:13`, built 2026-11-10 22:31 UTC [CONFIRMED, `lambda list-layer-versions`, `list-functions`] |
| Access patterns | Static read of every DynamoDB / SQLModel call site, excluding tests and `school_system/test_utility_service` |

## 2. Stores at a glance

| Store | Deployed config [CONFIRMED] | Template match |
|---|---|---|
| RDS `schooldb` | postgres **16.4**, db.t4g.micro, 20 GB gp3, single-AZ, private, encrypted, backup 7 d, DeletionProtection on, `default.postgres16` parameter group, IAM auth off, master password **not** managed by Secrets Manager, master user `ap***` | Matches `template.yaml:288-310` (DeletionPolicy/UpdateReplacePolicy Snapshot) |
| DynamoDB | 16 tables, all **PAY_PER_REQUEST**, **no TTL**, **PITR disabled**, deletion protection off, default SSE. One stream (`prod-membership-applications`) | Matches `template.yaml:1582-2033`, except DRIFT-1. Only `UsersTable` has `DeletionPolicy: Retain` (`template.yaml:1584`) |

`ListTables` shows only `prod-*` and `test-*` tables in the account/region. There are no unmanaged prod tables. [CONFIRMED]

## 3. Entity list

### RDS (20 tables; 19 app + `alembic_version`)
Row counts were not queried (policy). The whole prod RDS holds low thousands of rows [OWNER-CONFIRMED, 08 Q-7].

| Table | One line |
|---|---|
| program | One school program/year (WEEKDAY, WEEKEND, HAFIZ_*): price, book fee (cents), Stripe price id |
| academic_term | FALL/WINTER date range per program (informational; drives billing dates) |
| schedule | Time slot and days-of-week string |
| teacher | Staff member; `email` = Dynamo `users` PK |
| parent | Guardian; `email` = Dynamo `users` PK; spouse contact fields |
| student | Child profile |
| student_parent | Student↔parent junction with relationship_type |
| classroom | Class within a program; capacity, age band, teacher, schedule |
| enrollment | Student in a classroom (+ denormalised program_id); partial unique (student, program) when not DROPPED |
| conducted_classes | A held class session (lesson summary, homework S3 URL) |
| attendance | Per-student attendance for a conducted class |
| financial_aid_application | Parent's aid request; % granted; S3 folder |
| student_application | Application of a student to a program (status, consent, assessment, discount, payment method) |
| waitlist_entry | Waitlisted application per program |
| book_fee | One fee per (student, program); Stripe checkout session / payment intent |
| subscription | Stripe school subscription (PK = `sub_` id) per enrollment |
| pending_subscription | Deferred subscription creation until the term starts |
| cancellation_request | Parent's request to cancel an enrollment |
| school_system_settings | Key/value settings (e.g. Stripe product ids per program type) |
| alembic_version | Migration head marker |

### DynamoDB (16 tables, one entity per table; no single-table design or key prefixes)
| Table (`prod-` prefix) | Keys | Approx. items¹ | One line |
|---|---|---|---|
| users | `email` | 317 | Member profile, roles, membership state (system of record for identity/roles) |
| membership-applications | `email` + `application_date` | 68 | Membership applications; stream → email notifications |
| cancellation-requests | `email` + `request_date` | 3 | Membership/donation subscription cancel requests |
| subscriptions | `subscription_id` | 48 | Mirror of Stripe subscriptions (donations/membership) |
| customer-stripe-accounts | `email` + `account_name` | 277 | Stripe `cus_` id per (user, Stripe account) |
| payment-accounts | `account_name` | 3 | Per-Stripe-account keys and webhook secret (KMS-encrypted) |
| products | `id` | 2 | Donation/partner/membership products (3 shapes, `product_type`) |
| categories | `name` | 1 | Product categories + product_count counter |
| partners | `id` | 0 | Partner organisations |
| references | `id` | 13 | Referees (with base64 photos) |
| polls | `id` | 0 | Polls with embedded options and counts |
| votes | `poll_id_user_email` | 0 | One vote per (poll, user) |
| announcements | `id` | 0 | Announcements |
| donation-schedules | `schedule_id` | 0 | Scheduled (e.g. Ramadan) donations with embedded donation list |
| ramadan-config | `year` (N) | 0 | Ramadan dates per Hijri year |
| tax-receipts | `receipt_id` | 2 | Donation tax receipts (written by the Node `tax_receipt` Lambda) |

¹ `ItemCount` from `DescribeTable` metadata (refreshed about every 6 h). No items were read.

## 4. RDS schema notes

- 34 FKs, all `NO ACTION` (no `ON DELETE` in the dump). Only 2 secondary indexes: `enrollment_student_program_active_uq` (partial unique) and `ix_waitlist_entry_program_id_status`. Plus unique `parent.email`, `teacher.email`, `book_fee(student_id, program_id)`. [CONFIRMED `rds_schema.sql`]
- All status/enum columns are unconstrained `varchar` (no CHECK, no PG enum). Values are enforced only by Python enums in the models. [CONFIRMED]
- Money is **integer cents** (`program.price_in_cents`, `program.book_fee_in_cents`, `book_fee.amount_in_cents`). Discounts are integer percents with no range CHECK. There is no currency column; `"cad"` is hard-coded (`school_system/stripe_service/app.py:300`). [CONFIRMED]
- Timestamps are mixed: `timestamp` (no tz) on `teacher.joined_at`, `student_application.created_at/submitted_at`, `conducted_classes.class_date`; `timestamptz` on all tables from 0008 onward. [CONFIRMED]

### 4.1 DRIFT: SQLModel models vs migrated schema (`compare_metadata`)
| ID | Difference | Evidence | Label |
|---|---|---|---|
| DRIFT-M1 | 12 columns are `Enum(...)` in the models but `varchar` in the DB: academic_term.term_type, attendance.status, book_fee.status, cancellation_request.status, enrollment.enrollment_status, financial_aid_application.status, program.type, program.weekend_days, student_application.application_type/status, waitlist_entry.status. Enum member names equal their values, so stored strings match | `school_models/*.py` (e.g. `enrollment.py:10-14`); `compare_metadata` output | CONFIRMED |
| DRIFT-M2 | Model `datetime` maps to `UTCDateTime` (timestamptz) under sqlmodel 0.0.49, but the DB has `timestamp` without tz for teacher.joined_at, student_application.created_at/submitted_at, conducted_classes.class_date. The result depends on whichever unpinned sqlmodel the layer is built with | `school_models_layer/requirements.txt`; `compare_metadata`; layer `prod-school-models-layer:13` built 2026-11-10 | CONFIRMED (local); deployed = latest sqlmodel at 2026-11-10 [OWNER-CONFIRMED, 08 Q-10], so the same 0.0.49 behaviour unless a release landed between 2026-11-10 and the local install on 2026-11-11 [INFERRED] |
| DRIFT-M3 | Server defaults present in the DB but absent from the models: book_fee.status, cancellation_request.status, financial_aid_application.status, waitlist_entry.status (`'…'`), program.book_fee_in_cents (`0`) | `compare_metadata` | CONFIRMED |
| DRIFT-M4 | Indexes present in the DB but not declared in the models: `enrollment_student_program_active_uq`, `ix_waitlist_entry_program_id_status`. `alembic --autogenerate` would propose dropping both | `compare_metadata` (`remove_index`); 0008:51-55, 0016:61-67 | CONFIRMED |
| DRIFT-M5 | README says the models are in `school_system/school_models/` with `Base.metadata` and wired by `school_module.yaml`. Actually they are in `school_system/school_models_layer/school_models/` with `SQLModel.metadata`, wired by `template.yaml` | `school_system/db_migrations/README.md`; `env.py:8-12` | CONFIRMED |

Tables, columns, nullability, PKs, FKs and unique constraints otherwise match the models exactly. [CONFIRMED]

### 4.2 DRIFT: template vs deployed
| ID | Difference | Evidence | Label |
|---|---|---|---|
| DRIFT-1 | Deployed `prod-users` GSI is `phone-number-index` on `phone_number`, matching the code (`user/app.py:69`). The template's prod-only branch declares `phone-index` on `phonenumber`, so CloudFormation's stored state is stale. The template comment documents this, citing an out-of-band fix in `scripts/fix_prod_users_gsi.py:87,96` | `template.yaml:1589-1632`; `DescribeTable prod-users` | CONFIRMED |

### 4.3 Relationships the code depends on but no FK enforces
| From → To | Relied on at | Label |
|---|---|---|
| `parent.email` / `teacher.email` → Dynamo `users.email` | `school_models/parent.py:12`, `teacher.py:14`; `school_models/api_helpers.py:144-149`; FK to `user` dropped in 0003:24-39 | CONFIRMED (CROSS-STORE) |
| `teacher.email` ↔ `parent.email` (same person, used for teacher discount) | `student_application_service/app.py:306-310`; `classroom_enrollment_service/app.py:414-418`; `financial_service/app.py:161-165` | CONFIRMED |
| `enrollment` ↔ `student_application` via `(student_id, program_id)`, using `.first()` | `student_application_service/app.py:587-594, 1080-1089, 1598-1608`; `financial_service/app.py:1569-1575` | CONFIRMED |
| `book_fee` ↔ `student_application` via `(student_id, program_id)` | `financial_service/app.py:1355-1360`; `student_application_service/app.py:1779-1784` | CONFIRMED |
| `student_application.parent_id` must be linked to `student_id` in `student_parent` | Not checked at `student_application_service/app.py:841-843`; assumed at `:465-475` | CONFIRMED |
| `enrollment.program_id` = `classroom.program_id` (denormalised) | Mixed use: `placement_processor/app.py:69-74` vs `classroom_enrollment_service/app.py:146`. `update_classroom` can change program_id (`:1413-1414`) | CONFIRMED |
| `pending_subscription` / `waitlist_entry` columns describe the same student and program | Written at `student_application_service/app.py:1909-1918, 1462-1469`; per-column FKs only | CONFIRMED |
| Exactly one FALL and one WINTER term per program (no unique `(program_id, term_type)`) | `school_models/program_dates.py:24-29` | CONFIRMED |
| Saturday↔Sunday program pairing via `(type, weekend_days, start_year, end_year)` | `student_application_service/app.py:338-359` | CONFIRMED |
| `subscription.parent_id/enrollment_id` taken from Stripe metadata; ownership not checked | `stripe_webhook/app.py:96-146`; `stripe_service/app.py:223-227` | CONFIRMED |
| `school_system_settings.setting_value` = Stripe `prod_` id per program type; `program.stripe_price_id` must belong to it | `classroom_enrollment_service/app.py:73-78, 755-762, 801-826` | CONFIRMED |
| `financial_aid_application.s3_folder_url` is keyed by parent **email**, not by application | `financial_service/app.py:118-119, 798-800` | CONFIRMED |
| `cancellation_request.processed_by` → admin email | `financial_service/app.py:1615, 1757, 1769` | CONFIRMED |

## 5. DynamoDB access patterns

`layers/common/python` contains no DynamoDB code. Wrappers are per-Lambda helpers, except `school_models/api_helpers.py:81` (`caller_roles`/`require_admin`). There are no Batch* or Transact* calls in runtime code (only in `scripts/`). [CONFIRMED]

| Pattern | Table/Index | Key condition | Caller (file:line) |
|---|---|---|---|
| Get user (profile, existence, admin/role check, donor info) | users | GetItem `email` | `user/app.py:64,125,170,216,240`; `PostConfirmationTrigger/app.py:67`; `product/app.py:230`; `subscription/app.py:80`; `payment_account/app.py:86`; `categories/app.py:109`; `partners/app.py:110`; `ramadan_config/app.py:36`; `membership/app.py:148`; `webhook/app.py:73,351,402,483`; `membership_application/app.py:47,76,200`; `checkout/app.py:218`; `donation_scheduler/app.py:67`; `poll/app.py:337`; `school_system/identity_service/app.py:547,606`; `school_models/api_helpers.py:81` (run by `require_admin` on every school admin endpoint, about 63 call sites) |
| Phone uniqueness | users / phone-number-index | `phone_number = :p` | `user/app.py:69` |
| Create user | users | PutItem, cond `attribute_not_exists(email) AND attribute_not_exists(phone_number)` / **unconditional** | `user/app.py:106` / `PostConfirmationTrigger/app.py:70` |
| List users | users | **Scan** (Limit 50, client pagination) | `user/app.py:146` |
| Count users for membership id | users | **Scan Select=COUNT** (full table) | `webhook/app.py:223,227` |
| Update profile / membership / roles | users | UpdateItem `email` | `user/app.py:198,223,248,272`; `webhook/app.py:388,408,503`; `subscription/app.py:254`; `identity_service/app.py:558,618` |
| Applications by email (latest/list) | membership-applications | Query `email` (desc; Limit 1 or 50) | `webhook/app.py:359`; `membership_application/app.py:252` |
| Active-application check | membership-applications | Query `email` (ascending, no Limit, single page; status filtered in memory at `:204-207`) | `membership_application/app.py:203` |
| All applications | membership-applications | **Scan** | `membership_application/app.py:279` |
| Get / create / update application | membership-applications | `email`+`application_date` | `membership_application/app.py:306` / `:228` / `:324`; `webhook/app.py:423` |
| Application stream → SES email | membership-applications stream | INSERT/MODIFY records | `membership_application/app.py:147-177` (`template.yaml:2686-2691`) |
| Pending request for email | cancellation-requests | Query `email` + **Filter** `status` | `subscription/app.py:131` |
| Requests by status | cancellation-requests / status-request_date-index | `status = :s` (desc) | `subscription/app.py:181` |
| All requests | cancellation-requests | **Scan** | `subscription/app.py:179` |
| Get / create / approve / reject request | cancellation-requests | `email`+`request_date` | `subscription/app.py:222` / `:142` / `:244` / `:265` |
| My subscriptions | subscriptions / email-status-index | `email = :e [AND status = :s]` | `subscription/app.py:309` |
| Get subscription | subscriptions | GetItem `subscription_id` | `subscription/app.py:333,395,472` |
| Mirror Stripe subscription | subscriptions | PutItem (full overwrite) | `webhook/app.py:193` |
| Update status / amount / cancel flag | subscriptions | UpdateItem `subscription_id` | `subscription/app.py:360,440,503`; `webhook/app.py:538` |
| Stripe customer for (email, account) | customer-stripe-accounts | GetItem `email`+`account_name` | `subscription/app.py:101`; `customer_accounts/app.py:79,117,157,174`; `scheduled_donation/app.py:68`; `donation_scheduler/app.py:58`; `checkout/app.py:72,252,296`; `school_system/book_fee_checkout/app.py:45`; `school_system/stripe_service/app.py:54` |
| A user's customers | customer-stripe-accounts | Query `email` | `customer_accounts/app.py:97` |
| Create mapping | customer-stripe-accounts | PutItem, cond (`customer_accounts`) / **unconditional** (others) | `customer_accounts/app.py:54`; `checkout/app.py:84`; `book_fee_checkout/app.py:57`; `stripe_service/app.py:66` |
| Rotate / delete mapping | customer-stripe-accounts | `email`+`account_name` | `customer_accounts/app.py:149` / `:179` |
| Load Stripe keys / webhook secret | payment-accounts | GetItem `account_name` | `product/app.py:198`; `subscription/app.py:56`; `webhook/app.py:29`; `payment_account/app.py:105,125,155,180,210`; `scheduled_donation/app.py:45`; `donation_scheduler/app.py:40`; `membership/app.py:110`; `checkout/app.py:59`; `book_fee_checkout/app.py:32`; `stripe_service/app.py:41`; `school_system/stripe_webhook/app.py:49` |
| List accounts (decrypted) | payment-accounts | **Scan** (no pagination) | `payment_account/app.py:96` |
| Create / update / delete account | payment-accounts | `account_name` | `payment_account/app.py:169` / `:195` / `:215` |
| Products by account | products / account-index | `account_name = :a` | `product/app.py:293` |
| Products by category [and type] | products / category-index | `category = :c [AND product_type = :t]` | `product/app.py:307` |
| Products by type / the membership product | products / type-index | `product_type = :t` (Limit 1 for membership) | `product/app.py:315`; `webhook/app.py:106`; `membership/app.py:161` |
| All products | products | **Scan** | `product/app.py:318` |
| Get product | products | GetItem `id` | `product/app.py:342,535,767`; `webhook/app.py:123` |
| Create product | products | PutItem (`:437` unconditional; others `attribute_not_exists(id)`) | `product/app.py:437,497`; `membership/app.py:282` |
| Update product (`:703` optimistic lock on `default_price_id`) | products | UpdateItem `id` | `product/app.py:599,703,737,827`; `membership/app.py:408` |
| Donation stats counters | products | UpdateItem `id` (`SET total_raised += , donor_count += 1`) | `webhook/app.py:139` |
| Delete product | products | DeleteItem `id` | `product/app.py:783`; `membership/app.py:468` |
| List categories | categories | **Scan** | `categories/app.py:168` |
| Get / create / update / delete category | categories | `name` | `categories/app.py:199,331` / `:244` / `:301` / `:352` |
| Category product counter | categories | UpdateItem `ADD product_count ±1` | `product/app.py:157,178` |
| Partner exists (per partner id, loop) | partners | GetItem `id` | `product/app.py:137` |
| List / get / create / update / delete partner | partners | **Scan** / `id` | `partners/app.py:221` / `:251` / `:178` / `:296` / `:325` |
| Polls by status [and type] | polls / status-poll_type-index | `status = :s [AND poll_type = :t]` | `poll/app.py:71,75` |
| Polls due to open / close | polls / status-timestamp-index | `status = :s AND timestamp <= :now` | `poll/scheduler.py:18,48` |
| Get / create / update / delete poll | polls | `id` | `poll/app.py:186,236,300,310,328` / `:174` / `:292,383`; `poll/scheduler.py:28,36,56` / `poll/app.py:315` |
| Has user voted | votes | GetItem `poll_id_user_email` | `poll/app.py:101` (per listed poll), `:210` |
| Cast vote | votes | PutItem, cond `attribute_not_exists(poll_id_user_email)` | `poll/app.py:369` |
| User's votes | votes / user_email-index | `user_email = :u` (desc) | `poll/app.py:417` |
| Active announcements | announcements / status-publish_date-index | `status = 'active'` (desc, Limit 50) + in-memory `publish_date <= now` | `announcement/app.py:75` |
| All / get / create / update / delete announcement | announcements | **Scan** / `id` | `announcement/app.py:105` / `:124` / `:52` / `:152` / `:171` |
| List / get / create / update / delete reference | references | **Scan** / `id` | `reference/app.py:56` / `:125,154` / `:106` / `:138` / `:159` |
| Active schedules (daily job) | donation-schedules / status-index | `status = 'active'` (paginated) | `donation_scheduler/app.py:138` |
| My schedules | donation-schedules / email-created_at-index | `email = :e` (desc) | `scheduled_donation/app.py:142` |
| Get / create / cancel / progress schedule | donation-schedules | `schedule_id` | `scheduled_donation/app.py:154` / `:134` / `:168`; `donation_scheduler/app.py:232,245` |
| Ramadan config CRUD + public read | ramadan-config | `year` | `ramadan_config/app.py:71,95,139,155` / `:81` / `:120` / `:143` |
| Store receipt | tax-receipts | PutItem `receipt_id` | `tax_receipt/app.ts:74` |
| Receipts for email in a year | tax-receipts / email-issued_at-index | `email = :e AND issued_at BETWEEN` (+ Filter `type`) | `tax_receipt/app.ts:107` |

Unused GSIs (never queried in code): `votes.poll_id-index`, `subscriptions.account_name-status-index`, `customer-stripe-accounts.customer-id-index`. [CONFIRMED by grep]. Nothing outside the repo reads them either: `ConsumedReadCapacityUnits` = 0 on all three in 30 days, while the base table `prod-customer-stripe-accounts` had 965 [CONFIRMED, CloudWatch `AWS/DynamoDB`, 08 R-15].
Ops scripts that bulk-read or bulk-write prod tables (not runtime): `scripts/clear_prod_tables.py`, `dump_prod_tables.py`, `fix_prod_users_gsi.py`, `fix_prod_users_role_field.py`, `migrate_data.py`, `migrate_user_roles.py`, `rename_prod_field_names.py`. [CONFIRMED]

## 6. Cross-store links and duplicated data

### 6.1 Links
| From | To | How | Evidence |
|---|---|---|---|
| RDS `parent.email`, `teacher.email` | Dynamo `users.email` (PK) | Plain string; JWT `email` claim is the join key. No Cognito `sub` stored anywhere | `parent.py:12`; `api_helpers.py:63-68, 144-149` |
| RDS parent (email) | Dynamo `customer-stripe-accounts (email, 'schools')` → Stripe `cus_` | Customer id is **not stored in RDS**; resolved or created per call | `stripe_service/app.py:52-74`; `book_fee_checkout/app.py:43-65` |
| RDS ids `enrollment_id`, `parent_id`, `book_fee_id` | Stripe metadata (stripe-schools) | Webhook trusts metadata to write `subscription` / `book_fee` | `stripe_service/app.py:223-227, 303`; `book_fee_checkout/app.py:111`; `stripe_webhook/app.py:96-146` |
| RDS Stripe columns | stripe-schools account | `subscription.stripe_sub_id`, `program.stripe_price_id`, `book_fee.stripe_*`, `*.stripe_payment_method_id`, `school_system_settings.setting_value` (`prod_`) | §4.3; `stripe_service/app.py:26` (`"schools"` hard-coded) |
| Dynamo → RDS ids | — | None: no RDS id is stored in DynamoDB | CONFIRMED (grep) |

### 6.2 Duplicated or overlapping data and consistency
| Data | RDS | DynamoDB | Kept consistent? | Label |
|---|---|---|---|---|
| Person identity | `parent` / `teacher` row (email only) | `users` item | No. Created by two different Cognito triggers: PostConfirmation → Dynamo (`PostConfirmationTrigger/app.py:70`), PostAuthentication → RDS parent (`PostAuthenticationTrigger/app.py:21-33`, errors swallowed). An email change orphans the RDS rows | CONFIRMED / INFERRED (orphaning) |
| Teacher role | `teacher.is_active` | `users.role` (the authority) | Only via `identity_service` (Dynamo write → RDS write, no compensation, `:558→572`, `:618→632`). `user/app.py` can edit `role` without the RDS sync (`user/app.py:31,198`) | CONFIRMED |
| Children | `student` + `student_parent` (authoritative) | `users.dependants` (legacy; type list, present on 35 of 317 items, 34 non-empty [CONFIRMED, projection scan, counts only, 08 Q-9 evidence]) | No sync code [CONFIRMED] | OWNER-CONFIRMED (RDS `student` is authoritative, `dependants` is legacy, 08 Q-9) |
| Subscriptions | `subscription` (school, via `/v1/webhook/school`) | `subscriptions` (via `/v1/webhook/{accountName}`) | Separate writers. Both read the single `payment-accounts.webhook_secret` (`stripe_webhook/app.py:56-62`, `webhook/app.py:46-52`) | CONFIRMED code; stripe-schools has one enabled endpoint, `/dev/v1/webhook/school` (+4 disabled legacy Bubble endpoints), so `/v1/webhook/{accountName}` is not used by that account [CONFIRMED, `stripe webhook_endpoints list`, review 2026-11-12] |
| Cancellation requests | `cancellation_request` (per enrollment) | `cancellation-requests` (per email/day) | No sync. `subscription/app.py:93,117-124,236-268` accepts any `account_name` (including `schools`) and cancels in Stripe without touching RDS | CONFIRMED code |
| User names / donor address | — | Copied into `membership-applications`, `votes.user_data`, `tax-receipts` | Snapshots; never refreshed | CONFIRMED |
| Subscription product/amount | — | `subscriptions.product_name/amount` copied from Stripe/products | Overwritten by webhook PutItem only | CONFIRMED |

## 7. Migration history

| Item | Value |
|---|---|
| Count / chain | 24 migrations (0001→0024), linear, **single head** `0024_book_fee_exempt_manual`; no branches or merges [CONFIRMED `alembic heads`] |
| Local run | All 24 applied cleanly on postgres 16.4; no failures [CONFIRMED] |
| Extensions | None required (UUIDs are generated client-side, `school_models/base.py:9-14`) [CONFIRMED] |
| Raw SQL | 0002:186 `DELETE FROM program`; 0016:43-50 backfill `enrollment.program_id` + 0016:61-67 raw partial unique index; 0017:43-59 status-based `submitted_at` backfill [CONFIRMED] |
| Destructive or odd | 0002 changes all PKs String→UUID and Numeric→Integer money, assuming empty tables (:19-21); 0003 drops the `user` table (identity moves to DynamoDB); 0005 drops `is_approved`; 0006 drops/re-adds columns, assumes empty tables, renames `amount_granted`→`discount_percent_granted` (amount → percent); 0007 changes the PK of financial_aid_application (1:1 → N:1); 0014 drops `classroom.term_id` (reverses part of 0006); 0024 revision id shortened to fit `varchar(32)` |
| Indexes | Only one `op.create_index` in the whole chain (0008) |
| Runner | Lambda `MigrateFunction` (`school_system/db_migrations/app.py:16-26`) also accepts `downgrade`. Several downgrades cannot run on populated tables (0002, 0003, 0006, 0014) [INFERRED from NOT NULL adds without defaults] |
| Deployed revision | Head `0024_book_fee_exempt_manual` [OWNER-CONFIRMED, 08 Q-6]; not queried |
| Prod data at migration time | Tables were empty when 0002/0003/0006/0007/0014 ran (prod DB created 2026-08-19) [OWNER-CONFIRMED, 08 Q-8] |

## 8. Issues

| ID | Severity | Issue | Evidence | Impact |
|---|---|---|---|---|
| DM-1 | Critical | Payment-account GET routes have `Authorizer: NONE` and return **decrypted** Stripe secret keys with no admin check | `template.yaml:2896-2918`; `payment_account/app.py:94-112` | Anyone with the API URL can read live Stripe secrets (template and deployed API both [CONFIRMED]: `apigateway get-export` shows authorizer NONE on both routes, see 02 §3.1) |
| DM-2 | Critical | School approval charges the book fee and creates the Stripe subscription before the RDS commit (BookFee is only flushed) | `student_application_service/app.py:1820, 1850, 1897, 1923` | Card charged with no BookFee row; re-approval charges again |
| DM-3 | High | No Stripe `idempotency_key` anywhere; the scanner creates the subscription and only then deletes `pending_subscription` and commits | grep `idempotency_key` (none); `subscription_scanner/app.py:179-207`; `donation_scheduler/app.py:186-193` | Duplicate subscriptions or charges on retry |
| DM-4 | High | Email is the only identity key across both stores. It is case-sensitive and never normalised, with no FK; it comes from JWT, request body, Stripe or Cognito depending on the writer | §4.3, §6; no `.lower()` on email in the repo (grep) | Orphaned or duplicate users, missed lookups, wrong teacher discount. No live impact today: the Cognito pool is case-insensitive and `prod-users` holds 0 mixed-case emails and 0 case-insensitive duplicates [CONFIRMED, 08 R-13] |
| DM-5 | High | `customer.subscription.deleted` and invoice events are not handled by the school webhook | `stripe_webhook/app.py:367-373` | RDS `subscription.status` goes stale; cancels can't be reconciled |
| DM-6 | Critical | `webhook/app.py` membership branch returns from `finally` before mirroring the subscription; `subscription.updated` calls `.get()` on a list | `webhook/app.py:434-439`, `:455-457` | Membership subscriptions never reach `prod-subscriptions`; update handler errors |
| DM-7 | High | Full-table `Scan Select=COUNT` on users inside the Stripe webhook to build a "sequential" membership id; uniqueness not enforced | `webhook/app.py:223-243, 402-412` | Cost grows with table size; duplicate ids under concurrency |
| DM-8 | High | Index-key value errors: PostConfirmation writes `phone_number=""` (GSI hash key); poll create writes `timestamp=None` (GSI range key) | `PostConfirmationTrigger/app.py:23,70`; `poll/app.py:157,174` | Writes rejected, so user row or poll not created (INFERRED from DynamoDB index-key rules). In 30 days PostConfirmation had 80 invocations and Polls 17, both with 0 `Errors`; failures swallowed in code are not excluded by that metric [CONFIRMED, 08 R-20] |
| DM-9 | High | Client-supplied keys with no ownership check: `customer_accounts` can repoint any user's `customer_id` (later charged by the scheduler); unauthenticated `POST /v1/checkout/session` writes mappings; votes/application status taken from body | `customer_accounts/app.py:34-179`; `template.yaml:2509-2512`; `checkout/app.py:84`; `poll/app.py:321,337`; `membership_application/app.py:296-329` | Data integrity and fraud risk |
| DM-10 | High | No row locking on classroom capacity checks; placement consumes SQS concurrently | `placement.py:84-102`; `template.yaml:398-404` | Classrooms overbooked (INFERRED) |
| DM-11 | High | Non-atomic multi-store writes with no compensation: Stripe→Dynamo (membership, products, cancellations), Dynamo→RDS (roles), Stripe→RDS (discounts, programs, cancels) | `membership/app.py:225-291`; `identity_service/app.py:558→572`; `classroom_enrollment_service/app.py:586-595, 810-838`; `financial_service/app.py:1542-1547` | Stores diverge; orphaned Stripe objects |
| DM-12 | Medium | Lost updates from read-modify-write on embedded lists without conditions: poll `options` counts, `donations` list (cancel vs scheduler), `role` lists, `previous_customer_ids` | `poll/app.py:328,380-390`; `scheduled_donation/app.py:168`; `donation_scheduler/app.py:232,245`; `identity_service/app.py:618`; `user/app.py:248` | Wrong vote counts; cancelled schedule marked completed |
| DM-13 | Medium | Donation stats not idempotent: `checkout.session.completed` and `invoice.paid` both increment; no event dedupe; `highest_donation` is written as `0` on product create (`layers/common/python/models/product.py:167`, `product/app.py:434-437`) and never updated | `webhook/app.py:139, 592, 622` | Inflated totals and donor counts |
| DM-14 | Medium | Tax receipts not idempotent (random id, no dedupe on `payment_intent_id`, async invoke retried) | `tax_receipt/app.ts:74, 305-332` | Duplicate receipts inflate the annual aggregate |
| DM-15 | Medium | Scans in request paths: users, products, applications, cancellations, categories, partners, references, announcements, payment-accounts (the last unpaginated) | §5 rows marked **Scan** | Cost/latency grow with data; silent truncation at 1 MB |
| DM-16 | Medium | Unpaginated queries truncate at 1 MB: tax aggregate (with a post-read filter), poll scheduler, scheduled donations, customer list, active-application check | `tax_receipt/app.ts:107`; `poll/scheduler.py:18,48`; `scheduled_donation/app.py:142`; `customer_accounts/app.py:97`; `membership_application/app.py:203` | Missed records |
| DM-17 | Medium | N+1: votes GetItem per poll; users GetItem per application; partner GetItem per id; 1-3 GetItems per active schedule; RDS per-row queries and O(n²) sibling discount recomputes | `poll/app.py:83-101`; `membership_application/app.py:58,260,289`; `product/app.py:135-137`; `donation_scheduler/app.py:166-199`; `placement_processor/app.py:47-137`; `student_application_service/app.py:704-729` | Latency grows with data |
| DM-18 | Medium | RDS has only 2 secondary indexes; FK and filter columns are unindexed (e.g. `subscription.enrollment_id`, `pending_subscription.enrollment_id`, `enrollment.classroom_id`, `student_parent.parent_id`, `academic_term.program_id`, `student_application(student_id, program_id, status)`) | `rds_schema.sql`; query sites in §4.3 | Sequential scans as tables grow |
| DM-19 | Medium | Implicit (student, program) matching between enrollment, application and book_fee using `.first()` | §4.3 | Wrong row cancelled, exempted or approved |
| DM-20 | Medium | Hard deletes against `NO ACTION` FKs, e.g. `delete_student` always has a `student_parent` row | `identity_service/app.py:251-257, 424`; `classroom_enrollment_service/app.py:940,1082,1224,1474,1747,2302` | 500s; deletes impossible |
| DM-21 | Medium | Relational data in DynamoDB: email/account_name/category/partner_ids/poll_id references with no integrity; poll delete leaves votes; `categories.product_count` is a hand-maintained counter that can go negative | `poll/app.py:315`; `product/app.py:157-187, 580-590, 827-842` | Orphans and counter drift |
| DM-22 | Medium | Category update always fails: `#nm` in ConditionExpression is never defined | `categories/app.py:296-307` | Banner updates return 500 |
| DM-23 | Medium | Test mode silently falls back to `secret_live_key` when no test key exists | `stripe_service/app.py:45-46`; `checkout/app.py:64`; `scheduled_donation/app.py:50`; `donation_scheduler/app.py:45`; `book_fee_checkout/app.py:37` | Live charges from test configuration |
| DM-24 | Medium | Program price change is not pushed to Stripe (`stripe_price_id` unchanged) | `classroom_enrollment_service/app.py:885-928` | Billed amount differs from RDS price |
| DM-25 | Medium | Dynamo-side cancellation flow accepts `account_name=schools` and cancels in Stripe without touching RDS | `subscription/app.py:93,117-124,236-268` | RDS enrollment/subscription diverge |
| DM-26 | High | A literal `DBPassword` sits in `samconfig.toml [prod]` `parameter_overrides` (value masked here; whether it is the real password is [UNKNOWN]). RDS does not use managed secrets, and Lambdas get the password as an env var (`template.yaml` `DB_PASSWORD`) | `samconfig.toml` prod section; `DescribeDBInstances` (`MasterUserSecret` absent) | Credential in source control / function config |
| DM-27 | Medium | Model drift: models omit the two indexes and server defaults; datetime tz type depends on the unpinned sqlmodel | DRIFT-M2..M4 | `--autogenerate` would drop indexes; tz bugs |
| DM-28 | High | No PITR on any DynamoDB table; only `prod-users` has DeletionPolicy Retain | `DescribeContinuousBackups`; `template.yaml:1584` | No point-in-time recovery; stack delete removes data |
| DM-29 | Low | Low-cardinality GSI hash keys: `status` (polls ×2, cancellation-requests, donation-schedules, announcements), `product_type` | §5 | Hot partitions at scale (INFERRED; current volume tiny) |
| DM-30 | Low | Large items: base64 photos (≤350 KB) in `users` and `references`; `votes.user_data` copies the whole user item into 2 ALL-projected GSIs | `user/app.py:49`; `reference/app.py:30`; `poll/app.py:362` | ~3 items per 1 MB page; PII duplicated |
| DM-31 | Low | Inconsistent value formats: status casing (COMPLETE vs pending), `membership_status` mixes "none"/Stripe/"canceled", `subscriptions.updated_at` in 2 ISO formats + epoch fields, mixed tz/naive timestamps in RDS | `webhook/app.py:186-187,427,508`; `subscription/app.py:257,357`; §4 | Comparison/report bugs |
| DM-32 | Low | All RDS statuses are free `varchar` with no CHECK; stale enum comments in 0001; `EnrollmentStatus.COMPLETED` never set | §4; `0001_initial.py:76,167,193` | Invalid values possible |
| DM-33 | Low | Destructive migrations assume empty tables; several downgrades can't run on data | §7 | Unsafe rollback via `MigrateFunction`. No prod data was affected on the way up: tables were empty when they ran [OWNER-CONFIRMED, 08 Q-8] |
| DM-34 | Low | 3 GSIs never queried; `announcements` has a `ttl` model field but no TTL configured | §5 (0 read capacity in 30 days, 08 R-15); `models/announcement.py:40` | Storage/write cost; expired items kept |
| DM-35 | Medium | `Teacher` passes `require_admin` on every school admin endpoint; the owner says this is not intended | `school_models/api_helpers.py:29, 95-102` [CONFIRMED, 08 R-14]; intent [OWNER-CONFIRMED, 08 Q-12] | 27 teacher accounts can read and change all school data (see 02 API-5) |

## Open Questions

None remaining. Questions 1–10 were resolved on 2026-11-12 (08 Q-6 – Q-10, Q-12; R-13, R-14, R-15, R-20) and are reflected above. On `reference1/2`: they exist on 0 of 317 `prod-users` items (08 Q-9 evidence); their meaning in `prod-membership-applications` is not documented (no Phase 2 impact recorded in 08).

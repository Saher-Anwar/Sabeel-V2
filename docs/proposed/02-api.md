# 02 – API (target system)

Binding: `00-decisions.md` (ADR-01/02/06/07/08/11/13/14). Inputs (read-only): `current/02-api-endpoints.md`, `07-requirements.md`, `08-answers.md`. Everything is **[PROPOSED]**.
Reconciled with 01 and 03–08 on 2026-11-15 (00 CR-2): the Stripe-facing route names in §3.1 are canonical (00 "Canonical names"), and 03 uses them.
Scope: the public HTTP contract only. Schema, jobs and infra are in other docs.

## 1. Decisions: conventions

| # | Topic | Decision [PROPOSED] | Why / addresses |
|---|---|---|---|
| C-1 | Style | REST + JSON. Resources are **plural kebab-case nouns**. A state change is `POST /{id}/{verb}` (approve, cancel, submit). `status` is never written with PUT or PATCH. No verbs anywhere else | One rule replaces N-2…N-7 |
| C-2 | Base URL, version | `https://api.<domain>/v1`, no stage name; staging has its own domain. Inside v1 only additive changes. A breaking change means `/v2` side by side, with `Deprecation` and `Sunset` headers on the old route | NFR-17, Q-22, N-1 |
| C-3 | Namespaces | `/v1/school/…` = school data, staff view (one school, so no id: 08 P2-7). Flat paths (`/v1/students`, `/v1/student-applications`, …) = data owned by a parent or donor. `/v1/admin/…` = org-level platform administration only (users, RBAC, Stripe accounts and events; names fixed by 00 CR-1). Org content (products, announcements, …) is a plain resource gated by a permission | N-4, N-5; ADR-07 L1–L2 |
| C-4 | Account selection | One school (08 P2-7): no path, query or body carries a school id. No path, query or body carries a Stripe account or `Stripe-Context` (ADR-06). `purpose` (`donations`, `membership`, `school`) on `/payment-methods` and `/billing-portal-sessions` is a domain input that the server maps through the registry. A resource the caller may not see returns **404**, never 403 | NFR-29/30, STR-11, API-3, API-9 |
| C-4a | Visibility | A collection returns what the caller may see: own rows with `self`, every row in scope with the manage permission | Replaces the `/admin/x` vs `/x` pairs |
| C-5 | Methods | GET safe. POST creates or commands. **PUT** only for a natural-key replace (Ramadan year, attendance, assessment, discount attach). **PATCH** = JSON merge patch. DELETE has no body. Identity and filters never travel in a body or an email query | API-22, N-8 |
| C-6 | Success codes | 200 read or update · 201 + `Location` create · **202** queued command (C-10) · 204 delete or no content | |
| C-7 | Errors | Every error the app produces is `application/problem+json` (RFC 9457): `type` (`https://<api-domain>/problems/<code>`), `title`, `status`, `detail`, `code` (stable snake_case enum listed in the spec), `request_id`, and `errors[]` of `{pointer, code, detail}` for 422. Validation errors never echo input. Stripe text never reaches a client: `stripe.StripeError` becomes 502 `payment_provider_error` with fixed text; only Stripe's request ID is logged | N-11, API-17, ADR-02 |
| C-7a | Status map | 400 malformed, missing or invalid `Idempotency-Key`, bad cursor · 401 · 403 caller has no such permission anywhere · 404 missing or out of scope · 409 state conflict (`invalid_state`, `capacity_full`, `duplicate`, `idempotency_in_flight`) · 412 ETag mismatch · 422 validation, `idempotency_key_reused`, `limit` above max · 428 `If-Match` missing · 429 · 5xx | |
| C-8 | Gateway-made responses | The 401 from the authorizer, 429 throttling and 503/504 come from API Gateway as `{"message": …}`. An HTTP API cannot change that body, so clients must handle both shapes | Accepted limitation |
| C-9 | Idempotency | `Idempotency-Key` (UUID) is **required on every POST** except `/stripe/events` (dedup by event id) and `/uploads`. Scope = (user, method, path, key); stored for 24 h. Same key and body: replay the stored 2xx with `Idempotent-Replayed: true`. Same key, different body: 422. Same key still running: 409 + `Retry-After`. Only 2xx are stored. The key row commits in the same transaction as the business row and the outbox row. Commands that call Stripe inline (checkout and SetupIntent routes) commit the key as `in_flight` before the call; a duplicate gets the same 409 until it completes, and a retry may take over after 2 min (06 §2.3) | NFR-23, STR-6, API-11, ADR-11 |
| C-9a | Concurrency | Mutable resources carry `version`, returned as `ETag`. PATCH and PUT need `If-Match` (412 on mismatch, 428 if missing) | DM-3, ADR-11 |
| C-10 | Async | The database change commits synchronously. **Anything that needs a worker-key Stripe write goes through the outbox and returns 202 with `{id, status, resource_url}` and `Location: /v1/operations/{id}`** (the `api`-key inline calls of 03 §5 step 2 stay synchronous). `status` is `queued`, `running`, `succeeded` or `failed` (`failed` carries a `problem`); outbox `pending`/`paused` → `queued`, `sending` → `running`, `done` → `succeeded`, `dead` → `failed`, and the route builds `resource_url` from the aggregate (CR-6 §2.5). The operation id is the outbox row id. There is no other job API. Emails and receipts are always async and are not exposed | STR-8, ADR-11, API-20 |
| C-11 | Pagination | Cursor only. `limit` default 25, max 100 (above → 422). Query `cursor`; response `{items, next_cursor}` (null at the end). Order is `created_at DESC, id DESC` with a composite index (keyset, fetch limit+1). The cursor is opaque base64url JSON `{v, keys, q}`. `q` hashes the filters and sort, and a mismatch → 400 `invalid_cursor`. **Not signed:** the authorization filter is in every page's WHERE and all values are bound parameters, so a forged cursor can only reach rows the caller can already see. No total, except `include_total=true` on `/school/…` lists (counts are cheap at thousands of rows) | API-15, N-10, NFR-14 |
| C-12 | Filter, sort | Equality filters by named query param (`status`, `student_id`, …) plus `created_from` and `created_to`. `sort` is an allow-list per route (`-created_at` default). An unknown param → 422. Text search `q` only on `/admin/users` | |
| C-13 | Formats | ids: **UUIDv7** strings (PG 18 `uuidv7()`); Stripe ids are never used as API ids. Timestamps: RFC 3339 UTC with `Z`. Dates: `YYYY-MM-DD` (school dates are America/Halifax calendar days). Money: `amount_cents` (integer) + `currency` (`CAD`); the database stores `<name>_minor` + lowercase `cad`, mapped in the Pydantic models (05 D-7). Enums: lowercase snake_case. JSON keys: snake_case. Responses always include every field, using `null` | N-3, N-6, N-9 |
| C-14 | Rate limiting | API Gateway HTTP API has only stage and route throttles (no usage plans, no per-client limits). Stage default **50 rps / burst 100**, above the measured peak of 38 rps (NFR-4). Unauthenticated routes: 10 rps / 20 (public GETs), 25 / 50 (`/stripe/events`), 2 / 5 (`POST /public/checkout-sessions`, 08 P2-14). Lambda reserved concurrency (ADR-01) is the backstop. **No per-client limit** is accepted: every other write needs a Cognito login, and the guest checkout needs a single-use Turnstile token verified server-side | NFR-4, NFR-7, REQ-1, R-3 below |
| C-15 | OpenAPI | **Code-first.** The Pydantic models and routes generate the spec. CI exports `app.openapi()` to a committed `openapi.json`, fails on `git diff`, and runs `oasdiff breaking` against `main`. Stable `operationId`s. Each route declares `x-permission`, so permission changes show in the spec diff. `/docs` and `/openapi.json` are off in prod. Terraform defines `ANY /v1/{proxy+}` (JWT) plus the 11 public exceptions only, so the gateway holds no route list that can drift | D-* drift, ADR-02 |
| C-16 | Auth model | Cognito **access token** → HTTP API JWT authorizer; `sub` identifies the caller, and the `email` claim (added only when verified by a Pre Token Generation trigger) is read only to create, link and sync the `app_user` row (CR-7 §2.1). Permissions are read from Postgres on every request (ADR-08), never from Cognito groups, so revocation is immediate. Deny by default: every route calls `require(permission)`, and a CI test fails if a route has neither `require` nor a place in `PUBLIC_ROUTES` | API-2, API-5, API-7, FR-11/12 |
| C-17 | Uploads | One `POST /uploads` (purpose, content type, size) returns a presigned PUT. Resources attach by `upload_id`. The server picks the key prefix and the client never sends an S3 key. Aid documents have their own routes (private bucket) | API-12 |
| C-18 | Request id | `X-Request-Id`: the client's value if it is a UUID, otherwise the API Gateway request id (04 O-2). Returned as a response header and as `request_id` in problem bodies; stored as `correlation_id` in logs, outbox, notification and `stripe_event` rows and SQS attributes | NFR-24 |
| C-19 | Redirects | The client sends `return_path` (relative). The server checks it against an allow-list of front-end origins and builds the URL | API-14 |

Problem body (shape only): `{"type":".../problems/capacity_full","title":"Classroom is full","status":409,"code":"capacity_full","request_id":"…"}`.

## 2. Auth: permissions × default roles

Permissions are defined in code. Roles are rows in Postgres (FR-11), and the defaults below are seed data that `rbac.manage` can change: migration `0002` inserts them, and `migrate` assigns the first Admin (CR-7 §2.2). `self` and "any signed-in" are not stored: every active signed-in user holds them. Role assignments have no scope, because there is one school (08 P2-7). A role may be limited to program types (08 P2-42): it then holds only `school.*` permissions and grants them only on rows tied to a program of those types (program, term, classroom, application, enrolment, waitlist, book fee, cancellation, tuition subscription, conducted class, attendance; a student or parent through such a row). Rows tied to no single program (school settings, discount definitions, aid requests) need an unscoped role. Out-of-scope rows answer 404 (C-4); grants from several roles add up. Only `rbac.manage` assigns roles (C-2/Q-13). The Teacher role no longer reaches admin routes (FR-12).

| Permission | Covers | Admin | SchoolAdmin | Accounting | Committee | Teacher | Any signed-in |
|---|---|---|---|---|---|---|---|
| `self` | own rows: profile, children, applications, aid, donations, subscriptions, receipts, votes | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `school.read` | students, parents, terms, schedules, classrooms, enrollments, waitlist, applications (read), classes; never `medical_notes` (see `school.medical`) | ✓ | ✓ | ✓ | – (08 P2-16) | own classrooms | – |
| `school.medical` | `medical_notes` in student responses; without it the field is omitted. Guardians see their own children's notes under `self` (08 P2-17) | ✓ | ✓ | – | – | own classrooms | – |
| `school.setup` | programs, terms, schedules, classrooms, discounts, school staff alert lists (`/school/settings`) | ✓ | ✓ | – | – | – | – |
| `school.enrolment` | application decisions, enrollments, waitlist, book-fee exemption | ✓ | ✓ | – | – | – | – |
| `school.aid` | aid review, documents, decision | ✓ | ✓ | ✓ | – | – | – |
| `school.finance` | book fees, cancellations, payment statuses, pending subscriptions | ✓ | ✓ | ✓ | – | – | – |
| `school.attendance` | conducted classes, attendance | ✓ | ✓ | – | – | own classrooms | – |
| `catalog.manage` | products, categories, partners, membership product, banner and logo uploads | ✓ | – | – | – | – | – |
| `content.manage` | announcements, references, polls, Ramadan | ✓ | – | – | ✓ | – | – |
| `membership.review` | membership applications and cancellation requests | ✓ | – | – | ✓ | – | – |
| `users.read` | `/admin/users` | ✓ | – | – | – | – | – |
| `rbac.manage` | roles, assignments | ✓ | – | – | – | – | – |
| `stripe_account.manage` | Stripe account registry and rejected events (FR-15) | ✓ | – | – | – | – | – |
| `notifications.manage` | Failed and suppressed notifications (list, resend); the `payment_alerts` list for the donations and membership accounts (04 N-6) | ✓ | – | – | – | – | – |
| `audit.read` | `/admin/audit-events` (04 §2.5) | ✓ | – | – | – | – | – |
| `ops_alerts.read` | `/admin/alerts`: ops alarms in the portal's notifications dropdown (04 O-9, 08 P2-12) | ✓ | ✓ | – | – | – | – |

Route classes: **public (11)**: `GET /health`, `POST /stripe/events` (Stripe signature), `GET` list and item for products, categories and partners, `GET /ramadan-configs/{year}`, and the guest donation pair `POST /public/checkout-sessions` (Turnstile token) and `GET /public/checkout-sessions/{id}` (08 P2-14). **`any`** = a signed-in user. In the tables below, a school route with no permission named allows `self` with ownership filtering. Ownership is a repository filter (`WHERE parent_id = :me`), and a miss returns 404 (API-9).

## 3. Endpoints

Legend: `Page<T>` = cursor page (C-11). `Op` = 202 operation (C-10). `own` = ownership filter. `Idem` is implied on every POST (C-9). FR "BTL" = below the line in 07.

### 3.1 Platform and Stripe-facing

| Method | Path | Purpose | Auth/roles | Request (key fields) | Response | Sync/Async | FR |
|---|---|---|---|---|---|---|---|
| GET | `/v1/health` | Health: process up plus a DB ping (`SELECT 1`, 500 ms timeout); target of the `synthetic-check` job (04 O-6) | public, 10 rps | – | 200 `{status, checks: {db}}`; 503 with the failing check | Sync | NFR-26 |
| POST | `/v1/stripe/events` | Org event destination receiver (ADR-13) | public + signature; throttled; exempt from Idempotency-Key | raw thin-event body, `Stripe-Signature` | 200 for accepted **and** recorded rejects; 400 bad signature; 5xx only if persisting fails, so Stripe retries | Sync (dedup, enqueue) | FR-8, FR-16 |
| GET | `/v1/operations/{operation_id}` | Poll a queued command | creator, or the permission of the originating command | – | 200 `{id, status, resource_url, problem?}` | Sync | NFR-23 |
| POST | `/v1/uploads` | Presigned PUT | purpose-based: avatar `self`; banner, logo `catalog.manage` | `purpose`, `content_type`, `size` | 201 `{upload_id, url, fields, expires_in}` | Sync | FR-1, FR-7 |
| POST | `/v1/checkout-sessions` | Donation or membership Checkout (embedded); 03 U-1, U-2, U-4. Guests use `/public/checkout-sessions` (one-time only, 08 P2-14) | `any` | `product_id`, `amount_cents` (flexible products only), `quantity`, `return_path` | 201 `{id, client_secret, publishable_key}`; `id` = the `payment_attempt` id | Sync (Stripe, `api` key) | FR-6, FR-9 |
| GET | `/v1/checkout-sessions/{id}` | Status poll after the redirect (03 §7); syncs the session from Stripe when the attempt is not terminal and older than 5 s | `any`, own | – | 200 `{status}` (`open`, `processing`, `succeeded`, `failed`, `canceled`) | Sync (Stripe read when stale) | FR-6, STR-15 |
| POST | `/v1/public/checkout-sessions` | Guest one-time donation without an account (08 P2-14): embedded Checkout `mode=payment` on `donations`, no Customer, billing name and address required (03 U-1) | public; Turnstile token | `product_id` (a donation product), `amount_cents`, `email`, `return_path`, `bot_token`, optional `locale` (`en` default, or `ar`; email language, 08 P2-37) | 201 `{id, client_secret, publishable_key}`; 403 `bot_check_failed`; 422 if the product is not a one-time donation | Sync (Turnstile, then Stripe, `api` key) | FR-6, REV-09 |
| GET | `/v1/public/checkout-sessions/{id}` | Guest status poll after the redirect; same sync rule as the signed-in poll | public | – | 200 `{status}` only, no PII; 404 unless the attempt is a guest attempt | Sync (Stripe read when stale) | FR-6, STR-15 |
| POST | `/v1/setup-intents` | Save a card for scheduled donations (03 U-3) | `any` | `purpose` (`donations` only) | 201 `{id, client_secret, publishable_key}` | Sync (Stripe, `api` key) | FR-6 |
| GET | `/v1/payment-methods` | Saved cards (brand, last4, expiry) | `any`, own | `purpose` | 200 `Page<PaymentMethod>` | Sync (Stripe read) | FR-6 |
| POST | `/v1/billing-portal-sessions` | Customer portal link | `any`, own | `purpose`, `return_path` | 201 `{url}` | Sync | FR-6 |
| GET | `/v1/admin/stripe-accounts` | List registry rows | `stripe_account.manage` | filter `status`, `purpose` | 200 `Page<StripeAccount>` (ids, `publishable_key`, status, reason; no secret) | Sync | FR-15 |
| POST | `/v1/admin/stripe-accounts` | Register an account | `stripe_account.manage` | `stripe_account_id` (`acct_…`), `publishable_key`, `purpose` | 202 `Op`, row starts `pending`; 409 `active_account_exists`, already registered, or `account_ignored` (remove it from the ignore list first, 08 P2-5); 422 prefix or mode mismatch | **Async** (worker `GET /v1/account`) | FR-15, AC-4 |
| GET | `/v1/admin/stripe-accounts/{id}` | See verification status | same | – | 200 StripeAccount (`status`, `verified_at`, `reason`) | Sync | FR-15 |
| POST | `/v1/admin/stripe-accounts/{id}/verify` | Retry, or verify again before reactivation | same | – | 202 `Op` | Async | FR-15 |
| POST | `/v1/admin/stripe-accounts/{id}/probe` | Start the publishable-key probe (03 §3.4): a SetupIntent under the account, allowed while `pending` | same | – | 201 `{client_secret, publishable_key}` | Sync (Stripe, `api` key) | FR-15 |
| POST | `/v1/admin/stripe-accounts/{id}/confirm-probe` | Report whether Stripe.js retrieved the SetupIntent with the registered key; `api` cancels it; activates when the worker checks also passed | same | `retrieved` (bool) | 200 StripeAccount; `status_reason` `pk_mismatch` when false | Sync (Stripe, `api` key) | FR-15 |
| POST | `/v1/admin/stripe-accounts/{id}/deactivate` | Block an account (00 ADR-06 e) | same | `acknowledge_open_subscriptions` (bool) | 200 StripeAccount; 409 `open_subscriptions` + count (local mirror) when it is false and live subscriptions exist. Open Checkout Sessions are expired inline; off-session PaymentIntent cancels go to the outbox | Sync (+ outbox) | FR-15, FR-16 |
| POST | `/v1/admin/stripe-accounts/{id}/reconcile` | Run reconciliation for one account now (03 §9) | same | – | 202 `Op` | Async | FR-8, FR-16 |
| GET | `/v1/admin/ignored-stripe-accounts` | List org accounts the app ignores (08 P2-5) | `stripe_account.manage` | – | 200 `Page<IgnoredStripeAccount>` (`stripe_account_id`, `livemode`, `label`) | Sync | FR-15 |
| POST | `/v1/admin/ignored-stripe-accounts` | Ignore an org account: its events are dropped without an alarm and the adapter never calls it | same | `stripe_account_id` (`acct_…`), `label` (no PII) | 201; 409 `account_registered` if it is in the registry | Sync | FR-15 |
| DELETE | `/v1/admin/ignored-stripe-accounts/{id}` | Stop ignoring, for example before registering the account for the app | same | – | 204 | Sync | FR-15 |
| GET | `/v1/admin/stripe-events` | Inspect recorded and rejected events | `stripe_account.manage` | filter `status` (`rejected_*`, `ignored`), `stripe_account_ref` | 200 `Page<StripeEvent>` (no payload) | Sync | FR-16 |
| GET | `/v1/admin/notifications` | Failed, suppressed or bounced notifications | `notifications.manage` | filter `status`, `template` | 200 `Page<Notification>` (no body, masked address) | Sync | FR-13, MON-4 |
| POST | `/v1/admin/notifications/{id}/resend` | Resend after the cause is fixed: a new `queued` row with the same content | `notifications.manage` | – | 201 Notification (sent asynchronously) | Sync + queue | MON-4 |
| GET, PUT | `/v1/admin/notification-recipients/{topic}` | Staff alert list `payment_alerts` (donations and membership accounts); the school's lists are under `/school/settings` | `notifications.manage` | `emails[]` | 200 | Sync | FR-13 |
| GET | `/v1/admin/alerts` | Ops alarms for the portal's notifications dropdown (08 P2-12). `view=active`: CloudWatch alarms whose latest state is ALARM, plus RDS and Budgets events from the last 24 h; `view=recent`: every row from the last 30 days, newest first | `ops_alerts.read` | `view`, `limit` + `cursor` | 200 `Page<OpsAlert>` (alarm name, source, severity, state, reason, occurred_at, runbook; no PII) | Sync | NFR-19, MON-1 |
| GET | `/v1/admin/audit-events` | Audit trail | `audit.read` | filter `entity_type`, `entity_id`, `actor_app_user_id`, `created_from`, `created_to` | 200 `Page<AuditEvent>` | Sync | NFR-24 |

`POST /checkout-sessions`, `POST /public/checkout-sessions`, `POST /setup-intents`, `POST /student-applications/{id}/setup-intents`, `POST /book-fees/{id}/checkout-sessions` and the admin `probe` are the only routes that return a `client_secret`, and each returns `publishable_key` with it. The `id` they return is the `payment_attempt` id, and `GET /checkout-sessions/{id}` is the one status poll (03 §7). The price comes from the product (server side); `amount_cents` is accepted only inside the product's `min`/`max` (API-6, API-8).

### 3.2 Identity, users, RBAC

| Method | Path | Purpose | Auth/roles | Request (key fields) | Response | Sync/Async | FR |
|---|---|---|---|---|---|---|---|
| GET | `/v1/me` | Own profile + effective grants (each permission with its program types, 08 P2-42) | `any` | – | 200 User | Sync | FR-1, FR-11 |
| PATCH | `/v1/me` | Update own profile (never roles) | `any` | `first_name`, `last_name`, `avatar_upload_id`, `email_locale` (`en` or `ar`, 08 P2-37) | 200 User | Sync | FR-1 |
| GET | `/v1/me/parent-profile` | Own parent profile | `self` | – | 200 | Sync | FR-2 |
| PATCH | `/v1/me/parent-profile` | Spouse contact | `self` | `spouse_*` | 200 | Sync | FR-2 |
| GET | `/v1/admin/users` | List users | `users.read` | `q`, `role_id` | 200 `Page<User>` | Sync | FR-11 |
| GET | `/v1/admin/users/{user_id}` | One user | `users.read` | – | 200 | Sync | FR-11 |
| GET | `/v1/admin/permissions` | Code-defined permission list | `rbac.manage` | – | 200 | Sync | FR-11 |
| GET | `/v1/admin/roles` | List roles | `rbac.manage` | – | 200 `Page<Role>` | Sync | FR-11 |
| POST | `/v1/admin/roles` | Create role | `rbac.manage` | `name`, `permissions[]`, `program_types[]` (empty = all; 422 `permission_not_scopable` when a limited role holds a permission outside `school.*`, 08 P2-42) | 201 | Sync | FR-11 |
| GET | `/v1/admin/roles/{role_id}` | One role | `rbac.manage` | – | 200 | Sync | FR-11 |
| PATCH | `/v1/admin/roles/{role_id}` | Edit role | `rbac.manage` | `name`, `permissions[]`, `program_types[]` (same rule) | 200 | Sync | FR-11 |
| DELETE | `/v1/admin/roles/{role_id}` | Delete (409 if assigned) | `rbac.manage` | – | 204 | Sync | FR-11 |
| GET | `/v1/admin/role-assignments` | List | `rbac.manage` | `user_id`, `role_id`, `scope` | 200 `Page` | Sync | FR-11 |
| POST | `/v1/admin/role-assignments` | Grant a role (a Teacher assignment also creates the teacher record) | `rbac.manage` | `user_id`, `role_id` | 201 | Sync | FR-4, FR-11 |
| DELETE | `/v1/admin/role-assignments/{id}` | Revoke | `rbac.manage` | – | 204 | Sync | FR-4, FR-11 |

### 3.3 School setup (`/v1/school`)

| Method | Path | Purpose | Auth/roles | Request (key fields) | Response | Sync/Async | FR |
|---|---|---|---|---|---|---|---|
| GET | `…/settings` | Staff alert lists of the school (`application_submitted`, `tuition_payment_alerts`) | `school.setup` | – | 200 | Sync | FR-13 |
| PATCH | `…/settings` | Set those lists (04 §1.3) | `school.setup` | `application_notification_emails[]`, `tuition_payment_alert_emails[]` | 200 | Sync | FR-13 |
| GET | `…/programs` | List (signed-in users see active only) | `any` / `school.setup` (all) | `status` | 200 `Page<Program>` | Sync | FR-2, FR-4 |
| POST | `…/programs` | Create program; the Stripe product and price are created from the outbox | `school.setup` | `type`, `weekend_days`, `price_cents`, `book_fee_cents`, `max_classes`, `start_year`, `end_year` | 202 `Op` (program row exists, `stripe_sync=pending`) | **Async** | FR-4 |
| GET | `…/programs/{program_id}` | One program | `any` / `school.setup` | – | 200 | Sync | FR-2, FR-4 |
| PATCH | `…/programs/{program_id}` | Edit; a price change creates a new Stripe price (legacy did not push it) | `school.setup` | partial | 200, or 202 `Op` when the price changes | Sync / Async | FR-4 |
| DELETE | `…/programs/{program_id}` | Delete (409 if applications exist) | `school.setup` | – | 204 | Sync | FR-4 |
| GET, POST | `…/terms` | List, create term | `school.read`, `school.setup` | `program_id`, `term_type`, `name`, dates | 200 `Page`; 201 | Sync | FR-4 |
| GET, PATCH, DELETE | `…/terms/{term_id}` | One, edit, delete | `school.read`, `school.setup` ×2 | partial | 200; 200; 204 | Sync | FR-4 |
| GET, POST | `…/schedules` | List, create | as terms | `start_time`, `end_time`, `days_of_week` | 200 `Page`; 201 | Sync | FR-4 |
| GET, PATCH, DELETE | `…/schedules/{schedule_id}` | One, edit, delete | as terms | partial | 200; 200; 204 | Sync | FR-4 |
| GET | `…/classrooms` | List (a Teacher sees only their own) | `school.read` | `program_id`, `teacher_id` | 200 `Page` | Sync | FR-4, FR-12 |
| POST | `…/classrooms` | Create; discounts are recomputed | `school.setup` | `program_id`, `name`, `capacity`, `schedule_id`, `teacher_id`, `min_age`, `max_age` | 201; adds `operations[]` when repricing is queued | Sync + may enqueue | FR-4, FR-10 |
| GET | `…/classrooms/{classroom_id}` | One | `school.read` (Teacher: own) | – | 200 | Sync | FR-4, FR-12 |
| PATCH | `…/classrooms/{classroom_id}` | Edit; re-queue placement and repricing | `school.setup` | partial | 200 (+ `operations[]`) | Sync + may enqueue | FR-4, FR-10 |
| DELETE | `…/classrooms/{classroom_id}` | Delete (409 if enrolled) | `school.setup` | – | 204 | Sync | FR-4 |
| GET | `…/teachers` | Users holding Teacher in this school | `school.read` | `is_active` | 200 `Page` | Sync | FR-4 |
| GET, POST | `…/discounts` | List, create discount object (type, rule parameters) | `school.setup` | `type`, `name`, `params` | 200 `Page`; 201 | Sync | FR-10 |
| GET, PATCH, DELETE | `…/discounts/{discount_id}` | One, edit, delete | `school.setup` | partial | 200; 200 (+ `operations[]` if live subscriptions reprice); 204 | Sync + may enqueue | FR-10 |
| PUT | `…/programs/{program_id}/discounts/{discount_id}` | Attach a discount to a program | `school.setup` | – | 204 | Sync | FR-10 |
| DELETE | `…/programs/{program_id}/discounts/{discount_id}` | Detach | `school.setup` | – | 204 | Sync | FR-10 |

### 3.4 Enrolment, classes, attendance (`/v1/school`)

| Method | Path | Purpose | Auth/roles | Request (key fields) | Response | Sync/Async | FR |
|---|---|---|---|---|---|---|---|
| GET | `…/students` | List students | `school.read` | `enrollment_status` | 200 `Page` | Sync | FR-5 |
| GET | `…/parents` | List parents | `school.read` | – | 200 `Page` | Sync | FR-5 |
| GET | `…/enrollments` | List | `school.read` (Teacher: own) | `classroom_id`, `student_id` | 200 `Page` | Sync | FR-5 |
| POST | `…/enrollments` | Manual enrollment (`pending_confirmation`) | `school.enrolment` | `student_id`, `classroom_id`, `override_age_range` | 201; 409 `capacity_full` (row lock) | Sync | FR-5 |
| GET | `…/enrollments/{enrollment_id}` | One | `school.read` | – | 200 | Sync | FR-5 |
| PATCH | `…/enrollments/{enrollment_id}` | Edit | `school.enrolment` | partial | 200 | Sync | FR-5 |
| DELETE | `…/enrollments/{enrollment_id}` | Delete (409 if a live subscription exists; use cancel-subscription) | `school.enrolment` | – | 204 | Sync | FR-5 |
| POST | `…/enrollments/{enrollment_id}/move` | Move within the program | `school.enrolment` | `classroom_id`, `override_age_range` | 200 | Sync | FR-5 |
| POST | `…/enrollments/{enrollment_id}/cancel-subscription` | Admin cancels tuition | `school.finance` | `reason` | 202 `Op` | **Async** | FR-5 |
| GET | `…/waitlist` | List | `school.read` | `program_id`, `status` | 200 `Page` | Sync | FR-5 |
| GET | `…/waitlist/{entry_id}` | One | `school.read` | – | 200 | Sync | FR-5 |
| POST | `…/waitlist/{entry_id}/place` | Place into a classroom | `school.enrolment` | `classroom_id`, `override_age_range` | 201 Enrollment | Sync | FR-5 |
| POST | `…/waitlist/{entry_id}/cancel` | Cancel entry | `school.enrolment` | – | 200 | Sync | FR-5 |
| POST | `…/waitlist/{entry_id}/reset` | Delete enrollment, back to waiting | `school.enrolment` | – | 200 | Sync | FR-5 |
| GET, POST | `…/conducted-classes` | List, record a session | `school.read`, `school.attendance` (Teacher: own) | `classroom_id`, `class_date`, `start_time` (08 P2-43), `lesson_summary`, `homework_upload_id` | 200 `Page`; 201; 409 `duplicate` for the same classroom, date and start time | Sync | FR-5, FR-12 |
| GET, PATCH, DELETE | `…/conducted-classes/{class_id}` | One, edit, delete | `school.read`, `school.attendance` ×2 | partial | 200; 200; 204 | Sync | FR-5 |
| PUT | `…/conducted-classes/{class_id}/attendance` | Replace attendance | `school.attendance` | `entries[{student_id, status, notes}]` | 200 | Sync | FR-5 |
| GET | `…/conducted-classes/{class_id}/attendance` | Read | `school.read` | – | 200 | Sync | FR-5 |
| GET | `…/student-applications` | List all applications | `school.read` | `status`, `passed_assessment` | 200 `Page` | Sync | FR-5 |
| GET | `…/student-applications/{application_id}` | One | `school.read` | – | 200 | Sync | FR-5 |
| PUT | `…/student-applications/{application_id}/assessment` | Record teacher assessment | `school.enrolment` | `complete`, `notes` | 200 | Sync | FR-5 |
| POST | `…/student-applications/{application_id}/exempt-book-fee` | Exempt before approval | `school.enrolment` | – | 200 | Sync | FR-5 |
| POST | `…/student-applications/{application_id}/approve` | Approve: activate enrollment, charge book fee, create or defer the subscription | `school.enrolment` | `notes` | 202 `Op`; 409 `invalid_state` | **Async** (outbox) | FR-5 |
| POST | `…/student-applications/{application_id}/reject` | Reject | `school.enrolment` | `passed_assessment`, `notes` | 200 | Sync | FR-5 |
| GET | `…/pending-subscriptions` | Deferred tuition | `school.finance` | – | 200 `Page` | Sync | FR-5 |

### 3.5 Aid, book fees, cancellations, payments (`/v1/school`)

| Method | Path | Purpose | Auth/roles | Request (key fields) | Response | Sync/Async | FR |
|---|---|---|---|---|---|---|---|
| GET | `…/financial-aid-applications` | List | `school.aid` | `status` | 200 `Page` | Sync | FR-5 |
| GET | `…/financial-aid-applications/{aid_id}` | One | `school.aid` | – | 200 | Sync | FR-5 |
| GET | `…/financial-aid-applications/{aid_id}/documents` | List documents | `school.aid` | – | 200 | Sync | FR-5 |
| GET | `…/financial-aid-applications/{aid_id}/documents/{document_id}/download-url` | Presigned GET | `school.aid` | – | 200 `{download_url, expires_in}` | Sync | FR-5 |
| POST | `…/financial-aid-applications/{aid_id}/approve` | Approve with a discount; reprice linked subscriptions | `school.aid` | `discount_percent_granted` (0–100) | 202 `Op` | **Async** | FR-5, FR-10 |
| POST | `…/financial-aid-applications/{aid_id}/deny` | Deny | `school.aid` | `reason` | 200, or 202 `Op` if linked approved applications reprice | Sync / Async | FR-5 |
| GET | `…/payment-statuses` | Subscriptions with student and classroom | `school.finance` | – | 200 `Page` | Sync | FR-5 |
| GET | `…/book-fees` | List | `school.finance` | `status`, `student_id` | 200 `Page` | Sync | FR-5 |
| POST | `…/book-fees/{book_fee_id}/mark-paid` | Manual mark paid | `school.finance` | `note` | 200 | Sync | FR-5 |
| POST | `…/book-fees/{book_fee_id}/exempt` | Exempt | `school.finance` | – | 200 | Sync | FR-5 |
| GET | `…/cancellation-requests` | List | `school.finance` | `status` | 200 `Page` | Sync | FR-5 |
| POST | `…/cancellation-requests/{request_id}/approve` | Cancel Stripe subscription, drop enrollment | `school.finance` | – | 202 `Op` | **Async** | FR-5 |
| POST | `…/cancellation-requests/{request_id}/deny` | Deny (ends at term end) | `school.finance` | `reason` | 200 | Sync | FR-5 |

### 3.6 Parent-owned (flat; `self` + ownership)

| Method | Path | Purpose | Auth/roles | Request (key fields) | Response | Sync/Async | FR |
|---|---|---|---|---|---|---|---|
| GET | `/v1/students` | Own children | `self` | – | 200 `Page` | Sync | FR-2 |
| POST | `/v1/students` | Add a child | `self` | `first_name`, `last_name`, `date_of_birth`, `gender`, `relationship_type`, `medical_consent`, `photo_consent`, `medical_notes` (only with `medical_consent`; 08 P2-17) | 201; 422 `consent_required` | Sync | FR-2, NFR-22 |
| GET | `/v1/students/{student_id}` | One | `self`, own | – | 200 | Sync | FR-2 |
| PATCH | `/v1/students/{student_id}` | Edit; withdrawing `medical_consent` clears `medical_notes`, withdrawing `photo_consent` deletes the photo (08 P2-17) | `self`, own | partial | 200 | Sync | FR-2, NFR-22 |
| DELETE | `/v1/students/{student_id}` | Delete (409 if an application is not `created` or `withdrawn`) | `self`, own | – | 204 | Sync | FR-2 |
| GET | `/v1/student-applications` | Own applications | `self` | `status`, `student_id` | 200 `Page` | Sync | FR-2 |
| POST | `/v1/student-applications` | Apply; the student must be the caller's. `register_both_days` creates the paired application in the same transaction (05 `uq_program_offering`) | `self` | `student_id`, `program_id`, `application_type`, `financial_aid_application_id`, `register_both_days` | 201 (both ids when paired); 422 `aid_wrong_year` when the aid request's `start_year` differs from the program's (08 P2-41) | Sync | FR-2 |
| GET | `/v1/student-applications/{application_id}` | One, with `billing` state | `self`, own | – | 200 | Sync | FR-2, FR-3 |
| PATCH | `/v1/student-applications/{application_id}` | Edit consent and notes; an approved application is repriced | `self`, own | `application_type`, `consented`, `notes` (photo consent is on the student, 08 P2-17) | 200 (+ `operations[]`) | Sync + may enqueue | FR-2 |
| DELETE | `/v1/student-applications/{application_id}` | Delete only while `created` (else 409) | `self`, own | – | 204 | Sync | FR-2 |
| POST | `/v1/student-applications/{application_id}/setup-intents` | Create a SetupIntent to save a card | `self`, own | – | 201 `{client_secret, publishable_key}` | Sync (`api` key) | FR-2 |
| PUT | `/v1/student-applications/{application_id}/payment-method` | Attach the card (valid ≥ 90 days) | `self`, own | `payment_method_id` | 200; 422 `card_expires_soon` | Sync (Stripe read) | FR-2 |
| POST | `/v1/student-applications/{application_id}/submit` | `created` → `submitted`, waitlist, notify | `self`, own | – | 200 | Sync | FR-2 |
| POST | `/v1/student-applications/{application_id}/withdraw` | Withdraw | `self`, own | – | 200 | Sync | FR-2 |
| GET | `/v1/financial-aid-applications` | Own aid applications | `self` | `status` | 200 `Page` | Sync | FR-2 |
| POST | `/v1/financial-aid-applications` | Create for one school year; a grant lasts that year only (08 P2-41) | `self` | `start_year` | 201; 409 `duplicate` if a live request exists for that year | Sync | FR-2 |
| GET | `/v1/financial-aid-applications/{aid_id}` | One | `self`, own | – | 200 | Sync | FR-2 |
| PATCH | `/v1/financial-aid-applications/{aid_id}` | Edit while `submitted` | `self`, own | `notes` | 200 | Sync | FR-2 |
| DELETE | `/v1/financial-aid-applications/{aid_id}` | Delete while `submitted` | `self`, own | – | 204 | Sync | FR-2 |
| POST | `/v1/financial-aid-applications/{aid_id}/documents` | Presigned PUT for a document; the key is `aid-docs/<YYYY-YYYY>/<aid id>/<document id>` from the request's `start_year` (08 P2-48) | `self`, own | `content_type`, `filename` | 201 `{document_id, upload_url, expires_in}` | Sync | FR-2 |
| GET | `/v1/financial-aid-applications/{aid_id}/documents` | List | `self`, own | – | 200 | Sync | FR-2 |
| GET | `/v1/financial-aid-applications/{aid_id}/documents/{document_id}/download-url` | Presigned GET | `self`, own | – | 200 | Sync | FR-2 |
| GET | `/v1/book-fees` | Own children's book fees | `self` | `status` | 200 `Page` | Sync | FR-3 |
| POST | `/v1/book-fees/{book_fee_id}/checkout-sessions` | Pay a book fee (embedded Checkout, owner-confirmed 08 P2-29) | `self`, own | `return_path` | 201 `{id, client_secret, publishable_key}`; 409 if already paid | Sync (`api` key) | FR-3 |
| GET | `/v1/cancellation-requests` | Own requests | `self` | `status` | 200 `Page` | Sync | FR-3 |
| POST | `/v1/cancellation-requests` | Request enrollment cancellation | `self` | `enrollment_id`, `reason` | 201 | Sync | FR-3 |
| GET | `/v1/attendance` | Children's attendance | `self` | `student_id`, `from`, `to` | 200 `Page` | Sync | FR-3 |

### 3.7 Donations, membership, catalogue (org-level)

| Method | Path | Purpose | Auth/roles | Request (key fields) | Response | Sync/Async | FR |
|---|---|---|---|---|---|---|---|
| GET | `/v1/products` | List (public view: no account, no stats, active only unless managing) | public (`catalog.manage` sees all) | `type`, `category_id` | 200 `Page<Product>` | Sync | FR-6, FR-7 |
| GET | `/v1/products/{product_id}` | One | public | – | 200 | Sync | FR-6 |
| POST | `/v1/products` | Create; `type` = `donation`, `membership` or `partner`. At most one active membership product. The server picks the Stripe account from the type | `catalog.manage` | `type`, `name`, `price_cents`, `min_amount_cents`, `max_amount_cents`, `interval`, `category_id`, `partner_ids`, `banner_upload_id` | 202 `Op` (Stripe types); 201 (partner) | Async / Sync | FR-7, FR-9 |
| PATCH | `/v1/products/{product_id}` | Edit; a price change creates a new Stripe price | `catalog.manage` | partial | 200, or 202 `Op` | Sync / Async | FR-7 |
| DELETE | `/v1/products/{product_id}` | Archive (Stripe) or delete (partner) | `catalog.manage` | – | 202 `Op` or 204 | Async / Sync | FR-7 |
| GET | `/v1/categories` | List | public | – | 200 `Page` | Sync | FR-7 |
| GET | `/v1/categories/{category_id}` | One | public | – | 200 | Sync | FR-7 |
| POST | `/v1/categories` | Create | `catalog.manage` | `name`, `banner_upload_id` | 201 | Sync | FR-7 |
| PATCH | `/v1/categories/{category_id}` | Change name or banner (08 P2-28) | `catalog.manage` | `name`, `banner_upload_id` | 200 | Sync | FR-7 |
| DELETE | `/v1/categories/{category_id}` | Delete (409 if products use it) | `catalog.manage` | – | 204 | Sync | FR-7 |
| GET | `/v1/partners` | List | public | – | 200 `Page` | Sync | FR-7 |
| GET | `/v1/partners/{partner_id}` | One | public | – | 200 | Sync | FR-7 |
| POST | `/v1/partners` | Create | `catalog.manage` | `name`, `website_url`, `logo_upload_id` | 201 | Sync | FR-7 |
| PATCH | `/v1/partners/{partner_id}` | Edit | `catalog.manage` | partial | 200 | Sync | FR-7 |
| DELETE | `/v1/partners/{partner_id}` | Delete (409 if referenced) | `catalog.manage` | – | 204 | Sync | FR-7 |
| GET | `/v1/subscriptions` | Own donation and membership subscriptions | `self` | `status`, `purpose` | 200 `Page` | Sync | FR-6 |
| GET | `/v1/subscriptions/{subscription_id}` | One | `self`, own | – | 200 | Sync | FR-6 |
| PATCH | `/v1/subscriptions/{subscription_id}` | Change donation amount (inside the product's min and max; membership: 409 `amount_fixed`) | `self`, own | `amount_cents` | 202 `Op` | **Async** | FR-6 |
| POST | `/v1/subscriptions/{subscription_id}/cancel` | Cancel at period end (membership: 409 `approval_required`) | `self`, own | – | 202 `Op` | Async | FR-6 |
| POST | `/v1/subscriptions/{subscription_id}/resume` | Undo cancel | `self`, own | – | 202 `Op` | Async | FR-6 |
| GET | `/v1/membership-cancellation-requests` | Own requests, or all for reviewers | `self` / `membership.review` | `status` | 200 `Page` | Sync | FR-7 |
| POST | `/v1/membership-cancellation-requests` | Ask to cancel a membership; an admin approves (owner-confirmed 08 P2-30) | `self` | `subscription_id`, `reason` | 201; 409 open request | Sync | FR-7 |
| POST | `/v1/membership-cancellation-requests/{request_id}/approve` | Approve and cancel in Stripe | `membership.review` | – | 202 `Op` | **Async** | FR-7 |
| POST | `/v1/membership-cancellation-requests/{request_id}/reject` | Reject | `membership.review` | `reason` | 200 | Sync | FR-7 |
| GET | `/v1/membership-applications` | Own, or all for reviewers | `self` / `membership.review` | `status` | 200 `Page` | Sync | FR-9 |
| POST | `/v1/membership-applications` | Apply (email from the token) | `self` | `membership_type`, `references[]`, `dependants[]` | 201; 409 active application | Sync | FR-9 |
| GET | `/v1/membership-applications/{application_id}` | One | `self`, own / `membership.review` | – | 200 | Sync | FR-9 |
| POST | `/v1/membership-applications/{application_id}/approve` | Move to `pending_payment` (`active` is set only by Stripe events) | `membership.review` | – | 200 | Sync | FR-7, FR-9 |
| POST | `/v1/membership-applications/{application_id}/reject` | Reject | `membership.review` | `reason` | 200 | Sync | FR-7 |
| POST | `/v1/membership-applications/{application_id}/withdraw` | Applicant withdraws before paying (08 P2-44): from `submitted` or `pending_payment`; an open membership Checkout Session is expired first (`api` key); if it has already completed → 409 `invalid_state` | `self`, own | – | 200 | Sync (Stripe expire when a session is open) | FR-9 |
| GET | `/v1/donation-schedules` | Own schedules | `self` | – | 200 `Page` | Sync | FR-6 |
| POST | `/v1/donation-schedules` | Schedule off-session donations | `self` | `amount_cents`, `payment_method_id`, `dates[]` (≥ 1 day ahead) | 201 | Sync | FR-6 |
| POST | `/v1/donation-schedules/{schedule_id}/cancel` | Cancel pending dates (history kept) | `self`, own | – | 200 | Sync | FR-6 |
| GET | `/v1/tax-receipts` | Own receipts | `self` | `year` | 200 `Page` | Sync | FR-6 |
| POST | `/v1/tax-receipts` | Generate the yearly aggregate PDF and email it | `self` | `year` | 202 `Op` | **Async** | FR-6 |
| GET | `/v1/tax-receipts/{receipt_id}` | One, with a presigned `download_url` | `self`, own | – | 200 | Sync | FR-6 |

### 3.8 Community content (below the line)

| Method | Path | Purpose | Auth/roles | Request (key fields) | Response | Sync/Async | FR |
|---|---|---|---|---|---|---|---|
| GET | `/v1/announcements` | List; non-managers get published, unexpired items for their audience | `any` (`content.manage`: any status) | `status`, `audience` | 200 `Page` | Sync | BTL |
| GET | `/v1/announcements/{id}` | One | `any` | – | 200 | Sync | BTL |
| POST | `/v1/announcements` | Create | `content.manage` | `title`, `body`, `audience`, `status`, `publish_date`, `expires_at` | 201 | Sync | BTL |
| PATCH | `/v1/announcements/{id}` | Edit | `content.manage` | partial | 200 | Sync | BTL |
| DELETE | `/v1/announcements/{id}` | Delete | `content.manage` | – | 204 | Sync | BTL |
| GET | `/v1/references` | List | `any` | – | 200 `Page` | Sync | BTL |
| POST | `/v1/references` | Create | `content.manage` | `first_name`, `last_name`, `title`, `avatar_upload_id` | 201 | Sync | BTL |
| PATCH | `/v1/references/{id}` | Edit | `content.manage` | partial | 200 | Sync | BTL |
| DELETE | `/v1/references/{id}` | Delete | `content.manage` | – | 204 | Sync | BTL |
| GET | `/v1/polls` | List (own vote included) | `any` | `status` (required), `poll_type` | 200 `Page` | Sync | BTL |
| POST | `/v1/polls` | Create (draft) | `content.manage` | `title`, `poll_type`, `options[]`, `start_date`, `end_date`, `anonymous_voting` | 201 | Sync | BTL |
| GET | `/v1/polls/{id}` | One with counts | `any` | – | 200 | Sync | BTL |
| PATCH | `/v1/polls/{id}` | Edit; publish through `status` is allowed here because polls have no money or notification side effects | `content.manage` | partial | 200 | Sync | BTL |
| DELETE | `/v1/polls/{id}` | Delete with its votes | `content.manage` | – | 204 | Sync | BTL |
| POST | `/v1/polls/{id}/votes` | Vote (identity from token; member-only polls checked) | `self` | `selected_option` | 201; 403; 409 already voted | Sync | BTL |
| GET | `/v1/me/votes` | Own votes | `self` | – | 200 `Page` | Sync | BTL |
| GET | `/v1/ramadan-configs/{year}` | Read | public | – | 200; 404 | Sync | BTL |
| PUT | `/v1/ramadan-configs/{year}` | Create or replace | `content.manage` | `start_date`, `end_date`, `enabled` | 200 | Sync | BTL |
| DELETE | `/v1/ramadan-configs/{year}` | Delete | `content.manage` | – | 204 | Sync | BTL |

## 4. Old → new mapping

Every legacy method is counted once; the **#** column sums to 179 (`02-api-endpoints.md` §3.1). **Baseline change for every route:** new host without `/dev`, Cognito access token instead of ID token, problem+json errors, `{items, next_cursor}` lists, snake_case keys. "Breaking?" says what is beyond that baseline.

| # | Old endpoint | New endpoint(s) | Change | Breaking? |
|---|---|---|---|---|
| 1 | `POST /v1/users` | – | Removed: the `app_user` row is created on the first authenticated call from the Cognito `sub` (01 A-4; no Cognito trigger writes Postgres) | Yes, removed |
| 1 | `GET /v1/users/{email}` | `GET /v1/me`; `GET /v1/admin/users/{user_id}` | Own profile through `/me`; others need `users.read`; UUID not email | Yes, path |
| 1 | `GET /v1/users` | `GET /v1/admin/users` | Permission added; no inline pictures | Yes, path |
| 1 | `PUT /v1/users/{email}` | `PATCH /v1/me` | Profile only. Role writes move to `/admin/role-assignments` | Yes, path, body |
| 2 | `POST` and `DELETE /v1/users/{email}/sub-roles` | `POST`, `DELETE /v1/admin/role-assignments` | Replaced by scoped RBAC | Yes |
| 1 | `PUT /v1/users/{email}/membership` | – | Removed: membership state follows Stripe events | Yes, removed |
| 4 | `/v1/membership/application` (POST, GET, PUT) and `GET /v1/membership/applications` | `/v1/membership-applications` (POST, GET list, GET one, `approve`, `reject`, `withdraw` (08 P2-44)) | One collection, plural; status only through actions; `email` comes from the token | Yes |
| 4 | `PUT, GET, PATCH, DELETE /v1/membership` | `/v1/products` with `type=membership` | The membership product is an ordinary product | Yes |
| 7 | `/v1/products` ×2 GET, `POST /products/stripe`, `POST /products/partner`, `PATCH`, `DELETE`, `POST /products/banner/upload-url` | `/v1/products`, `/v1/products/{id}`, `POST /v1/uploads` | The two POSTs merge into `type`; public view hides `account_name` and stats; 202 for Stripe writes | Yes, body, response |
| 5 | `/v1/categories`: GET ×2, POST, DELETE, `banner/upload-url` | same paths with `{category_id}`; `POST /v1/uploads` | Id instead of name; upload through `/uploads` | Yes, path |
| 1 | `PATCH /v1/categories/{categoryName}` | `PATCH /v1/categories/{category_id}` | Kept and fixed: the legacy handler always fails (API-13), and the current portal's change-banner screen calls it (08 P2-28, which replaces Q-15's "unused") | Yes, path |
| 6 | `/v1/partners`: GET ×2, POST, PATCH, DELETE, `logo/upload-url` | same paths; `POST /v1/uploads` | Delete returns 409 when referenced | Yes, small |
| 6 | `/v1/announcements`: POST, GET, `GET /all`, GET one, PATCH, DELETE | `/v1/announcements` (5 routes) | `/all` becomes `status` for managers; audience and expiry are enforced; `content.manage` on writes | Yes |
| 4 | `/v1/reference` (GET, POST), `/v1/reference/{id}` (PUT, DELETE) | `/v1/references` (GET, POST, PATCH, DELETE) | Plural; PUT becomes PATCH | Yes |
| 6 | `/v1/polls`, `/v1/poll`, `/v1/poll/{id}` (GET, PUT, DELETE), `/v1/poll/{id}/vote` | `/v1/polls` (list, create), `/v1/polls/{id}` (GET, PATCH, DELETE), `POST /v1/polls/{id}/votes` | Plural; `user_email` removed (identity from token); write permission added | Yes |
| 1 | `GET /v1/user/{userEmail}/votes` | `GET /v1/me/votes` | Own votes only | Yes |
| 4 | `/v1/admin/ramadan-config` POST, `/{year}` PUT, DELETE; `GET /v1/ramadan-config/{year}` | `/v1/ramadan-configs/{year}` GET, PUT, DELETE | POST and PUT merge into PUT | Yes, path |
| 2 | `POST /v1/checkout/session`, `GET /v1/checkout/session-status` | `POST /v1/checkout-sessions`, `GET /v1/checkout-sessions/{id}` | Server-side price; no `account_name`, `email` or free `return_url`; `publishable_key` returned; JWT required (guests: `/v1/public/checkout-sessions`, one-time donations only, 08 P2-14) | Yes, body, auth |
| 1 | `POST /v1/checkout/setup` | – | Removed: always fails, not used [Q-15]. Saving a card lives under applications | No caller |
| 2 | `GET /v1/checkout/payment-methods`, `POST /v1/checkout/portal` | `GET /v1/payment-methods`, `POST /v1/billing-portal-sessions` | `email` and `account_name` replaced by the token plus `purpose` | Yes |
| 5 | `/v1/customer-stripe-account` (POST, GET, PUT, DELETE), `GET …-accounts` | – | Removed: an internal mapping with 0 invocations; the server owns the customer mapping (ADR-07) | Yes, removed |
| 3 | `GET /v1/payment-accounts`, `GET /v1/payment-account/{name}`, `…/public-key` | – | Removed (API-1): no secret is stored and the publishable key comes with each `client_secret` | Yes. The portal uses `/public-key` [Q-14] and must stop |
| 3 | `POST`, `PUT`, `DELETE /v1/payment-account*` | `POST /v1/admin/stripe-accounts`, `…/verify`, `…/deactivate` | Register by account id and publishable key; no secret fields; deactivate instead of delete | Yes, body |
| 1 | `DELETE /v1/subscription` (body) | `POST /v1/membership-cancellation-requests` | No body on DELETE | Yes |
| 1 | `GET /v1/subscription/cancellations` | `GET /v1/membership-cancellation-requests` | Renamed | Yes |
| 1 | `PUT /v1/subscription/cancellation` | `POST …/{id}/approve`, `…/reject` | Action routes | Yes |
| 1 | `GET /v1/subscriptions` | `GET /v1/subscriptions` | Same path; cursor pagination | Baseline only |
| 1 | `DELETE /v1/subscriptions/{id}` | `POST …/{id}/cancel` | Cancel at period end; 202 | Yes |
| 1 | `PATCH /v1/subscriptions/{id}` | `PATCH …/{id}` | Min and max enforced, membership fixed; 202 | Yes, behaviour |
| 1 | `PUT /v1/subscriptions/{id}/resume` | `POST …/{id}/resume` | Method; 202 | Yes |
| 3 | `/v1/donations/schedules` POST, GET, DELETE | `/v1/donation-schedules` POST, GET; `POST …/{id}/cancel` | Renamed; DELETE becomes an action | Yes |
| 2 | `POST /v1/tax-receipt/aggregate`, `GET /v1/tax-receipts` | `POST /v1/tax-receipts` (202), `GET /v1/tax-receipts[/{id}]` | Create as a resource; async | Yes |
| 1 | `POST /v1/webhook/{accountName}` | `POST /v1/stripe/events` | One org destination; account taken from the verified event `context` | Stripe side only |
| 1 | `POST /v1/webhook/school` | `POST /v1/stripe/events` | Same | Stripe side only |
| 6 | `/v1/students` (POST, GET), `/v1/students/{id}` (GET, PATCH, DELETE), `GET /v1/admin/students` | `/v1/students` ×5; `GET /v1/school/students` | Admin list moves under the school; DELETE refused when applications are live | Yes, path, behaviour |
| 2 | `GET`, `PATCH /v1/identity/parents/me` | `GET`, `PATCH /v1/me/parent-profile` | Renamed | Yes, path |
| 1 | `GET /v1/admin/parents` | `GET /v1/school/parents` | Under the school | Yes, path |
| 2 | `POST`, `DELETE /v1/identity/roles` | `POST`, `DELETE /v1/admin/role-assignments` | Only `rbac.manage` (API-5) | Yes |
| 1 | `POST /v1/admin/stripe/products` | – | Removed: program creation creates the product and price through the outbox | Yes, removed |
| 5 | `/v1/admin/programs` (POST, GET list, GET, PATCH, DELETE), `GET /v1/programs` | `/v1/school/programs[/{pid}]` | Under `/school`; signed-in users see active programs only | Yes, path |
| 5 | `/v1/admin/academic-terms[/{id}]` | `/v1/school/terms[/{tid}]` | Renamed, under `/school` | Yes, path |
| 5 | `/v1/admin/schedules[/{id}]` | `/v1/school/schedules[/{sid}]` | Under `/school` | Yes, path |
| 6 | `/v1/admin/classrooms[/{id}]`, `GET /v1/admin/teachers` | `/v1/school/classrooms[/{cid}]`, `…/teachers` | Under `/school`; Teacher sees own classrooms | Yes, path |
| 6 | `/v1/admin/enrollments[/{id}]`, `…/{id}/move` | `/v1/school/enrollments[/{eid}]`, `…/move` | Under `/school`; 409 on capacity | Yes, path |
| 5 | `/v1/admin/waitlist[/{id}]`, `…/place`, `…/cancel`, `…/reset` | `/v1/school/waitlist[/{wid}]` + the same 3 actions | Under `/school` | Yes, path |
| 7 | `/v1/admin/conducted-classes[/{id}]`, `…/attendance` PUT, GET | `/v1/school/conducted-classes[/{cid}]`, `…/attendance` | Under `/school`; Teacher limited to own classrooms | Yes, path |
| 1 | `GET /v1/my-children/attendance` | `GET /v1/attendance` | Renamed, filterable | Yes, path |
| 9 | `/v1/student_applications` (POST, GET, GET one, PATCH, DELETE), `…/withdraw`, `…/payment-method/setup-intent`, `…/payment-method`, `…/submit` | `/v1/student-applications` (same 5 routes), `…/withdraw`, `POST …/setup-intents`, `PUT …/payment-method`, `…/submit` | Kebab-case; `client_secret` comes with `publishable_key`; DELETE only while `created`; `student_id` ownership checked (API-9) | Yes, path, response |
| 2 | `POST /v1/student_applications/{id}/reject`, `…/approve` | `POST /v1/school/student-applications/{id}/reject`, `…/approve` | Under the school; approve is 202 | Yes |
| 2 | `POST /v1/admin/student_applications/{id}/exempt-book-fee`, `…/teacher-assessment` | `POST …/exempt-book-fee`, `PUT …/assessment` | Under the school; PUT for the replace | Yes, path |
| 1 | `GET /v1/admin/student_applications` | `GET /v1/school/student-applications` | Under the school | Yes, path |
| 1 | `GET /v1/admin/pending-subscriptions` | `GET /v1/school/pending-subscriptions` | Under the school | Yes, path |
| 1 | `POST /v1/admin/student_applications/{id}/financial-aid` (deployed, no handler) | – | Removed (API-21) | None, never worked |
| 8 | `/v1/financial_aid_applications` (POST, GET, GET one, PATCH, DELETE), `…/documents/upload-url`, `…/documents`, `…/documents/download-url` | `/v1/financial-aid-applications` (same 5), `POST …/documents`, `GET …/documents`, `…/documents/{document_id}/download-url` | Kebab-case; documents addressed by id, not by client-chosen key | Yes, path, body |
| 6 | `GET /v1/admin/financial_aid_applications[/{id}]`, `…/documents`, `…/documents/download-url`, `…/approve`, `…/deny` | `/v1/school/financial-aid-applications[/{id}]`, `…/documents`, `…/documents/{did}/download-url`, `…/approve`, `…/deny` | Under the school; `school.aid`; discount 0–100; approve is 202 | Yes |
| 1 | `GET /v1/admin/payment-statuses` | `GET /v1/school/payment-statuses` | Under the school | Yes, path |
| 2 | `GET /v1/book-fees`, `POST /v1/book-fees/{id}/checkout` | `GET /v1/book-fees`, `POST …/{id}/checkout-sessions` | Embedded Checkout with `client_secret`; `return_path` allow-listed (API-14) | Yes, response |
| 3 | `GET /v1/admin/book-fees`, `…/mark-paid`, `…/mark-exempt` | `GET /v1/school/book-fees`, `…/mark-paid`, `…/exempt` | Under the school | Yes, path |
| 2 | `POST`, `GET /v1/cancellation-requests` | same paths | Cursor pagination | Baseline only |
| 3 | `GET /v1/admin/cancellation-requests`, `…/approve`, `…/deny` | `/v1/school/cancellation-requests`, `…/approve` (202), `…/deny` | Paginated (it was not); under the school | Yes |
| 1 | `POST /v1/admin/enrollments/{id}/cancel-subscription` | `POST /v1/school/enrollments/{id}/cancel-subscription` | Under the school; 202 | Yes |
| **179** | **Total, must equal the legacy count** | | | |

Not in the legacy API (new): `/school/settings` (2 routes), discounts (7), `/operations/{id}`, `/uploads` (replaces the 4 upload-url routes and the S3-key fields), `/health`, `POST /setup-intents`, `/public/checkout-sessions` (2 routes, 08 P2-14), `/admin/stripe-accounts/{id}/probe`, `…/confirm-probe`, `…/reconcile`, `/admin/ignored-stripe-accounts` (3 routes, 08 P2-5), `/admin/stripe-events`, `/admin/notifications` (list, resend), `/admin/notification-recipients/{topic}`, `/admin/audit-events`, `/admin/alerts` (08 P2-12), `/admin/roles`, `/admin/permissions`, `/admin/role-assignments` (GET).

### 4.1 Removed, and why

| Removed | Count | Why | Issue |
|---|---|---|---|
| `GET /payment-account*` ×3 | 3 | Returned live secrets to anyone; no secret exists now | API-1 |
| `/customer-stripe-account*` | 5 | Internal mapping, 0 invocations, identity from body | API-3, API-13 |
| `POST /users`, `…/sub-roles` ×2, `PUT …/membership` | 4 | Profile comes from the Cognito `sub`; roles are RBAC; membership follows events | API-2, DM-4 |
| `POST /checkout/setup` | 1 | Always fails and is unused [Q-15]. (`PATCH /categories` is kept and fixed, 08 P2-28) | API-6 |
| `POST /admin/stripe/products` | 1 | Done by program creation through the outbox | STR-31 |
| `…/financial-aid` (no handler) | 1 | Dead route | API-21 |
| `POST /webhook/{accountName}`, `/webhook/school` | 2 | Replaced by the org destination | ARC-7, STR-28 |

## 5. Client compatibility

**Hard switch, no adapter, no dual versioning.** The Amplify portal is the only client [NFR-16, Q-21]. It must change its URL, token and auth flow at cutover anyway [Q-22, R-3]. A shim would have to keep the shapes that caused API-1, API-2, API-3 and STR-11 (`email` in bodies, `account_name`, public key routes), and it would double the test surface. The new `/v1` is a fresh contract, so there is nothing to translate. At cutover (ADR-12): the portal is released against the new API → Amplify `NEXT_PUBLIC_API_URL` is re-pointed → the legacy API stays read-only for 30 days, then is deleted. Every user signs in once more, because the token type changes with the new Cognito pool (ADR-08, lazy user migration).

| Portal change required | Source |
|---|---|
| Base URL `https://api.<domain>/v1`; send the **access** token | C-2, C-16 |
| Parse problem+json, plus the gateway `{"message"}` shape on 401/429 | C-7, C-8 |
| Lists: `limit` + `cursor`, read `items` + `next_cursor` (no offset) | C-11 |
| Add an `Idempotency-Key` to every POST; send `If-Match` on PATCH and PUT | C-9, C-9a |
| Handle 202: poll `/operations/{id}` or re-read the resource | C-10 |
| Take `publishable_key` from the `client_secret` response; drop `/payment-account/*/public-key` | ADR-06 (d) |
| After a Checkout redirect, poll `GET /v1/checkout-sessions/{id}` for up to 30 s; never trust the redirect | 03 §7 |
| Stop sending `email`, `user_email`, `account_name`, `price` or `return_url`; send `return_path` | C-4, C-19 |
| Use `/school/…` staff paths; ids are UUIDs, not emails | C-3, C-13 |
| Upload through `/uploads` and send `upload_id`, not an S3 key | C-17 |
| Notifications dropdown: poll `GET /v1/admin/alerts?view=active` every 60 s for users with `ops_alerts.read`; show severity, reason and the runbook link | 04 O-9, 08 P2-12 |
| Guest donations (campaign pages and `/donate`): one-time only. Render the Turnstile widget, send `bot_token` and `email` to `POST /v1/public/checkout-sessions`, poll `GET /v1/public/checkout-sessions/{id}`; a monthly gift asks the donor to sign in | 08 P2-14 |
| Child form: separate consent checkboxes for medical info and photos, with the wording version; medical notes need the first. Staff views omit `medical_notes` without `school.medical` | 08 P2-17 |

The contract is frozen from `openapi.json` on staging. The portal builds against staging, and cutover waits for the portal's checks to pass (R-3).

## 6. Traceability: Phase 1 Critical and High issues

| Issue | Resolved by |
|---|---|
| API-1 (Critical) | Payment-account GETs removed; the registry holds no secret (§4.1, ADR-06) |
| API-2 (Critical) | `role` cannot be written through the profile; role routes need `rbac.manage` (C-16, §3.2) |
| API-10 (Critical) | One signature-verified receiver, dedup by event id, re-fetch (§3.1, ADR-13) |
| API-3 | Identity from the token; scope from path or row (C-4, C-5) |
| API-4 | `membership.review` on approve and reject; `active` set only by events (§3.7) |
| API-5 | Teacher removed from admin routes; permissions are per area (§2) |
| API-6 | Server-side price, min/max, quantity bounds; `setup` route removed (§3.1) |
| API-7 | `content.manage` on all content writes (§3.8) |
| API-8 | `amount_cents` within the product's min/max; membership fixed (§3.7) |
| API-9 | Ownership filter and 404 (§2, §3.6) |
| API-11 | `Idempotency-Key`, outbox, and operations (C-9, C-10) |
| Medium, closed here | API-12 (C-17), API-13 (§4.1), API-14 (C-19), API-15 (C-11), API-17 (C-18, ADR-02), API-18 (public view), API-19 (409 `duplicate`, unique keys), API-20 (operations), API-22 (C-5) |
| Not in this doc | API-16 (test-mode key fallback): the adapter's environment-mode check, in 03-stripe |

## Alternatives rejected

| Alternative | Why not |
|---|---|
| Design-first OpenAPI with generated server stubs | A second source of truth next to the Pydantic models; the legacy spec already drifted |
| One route per path in API Gateway | A route list that can drift from the app (D-*); the app owns routing |
| Offset pagination | Unstable under writes, and the legacy `limit`/`offset` plus `next_token` mix is N-10 |
| Signed cursors | Needs an extra secret; authorization is in the WHERE clause, so a forged cursor reveals nothing |
| Cognito groups as roles | Static and revoked only at token expiry (ADR-08) |
| `Stripe-Account` or account id in requests | Violates NFR-28/29 and STR-11 |
| A shim for the old routes | See §5 |
| GraphQL | One known client, simple resources, and the gateway and JWT authorizer fit REST |
| `/admin` prefix on all staff routes | Splits the same resource across two paths (N-5); permissions already gate it |
| Async-only commands everywhere | Only Stripe writes need the outbox (ADR-11); the rest stay synchronous |

## Risks

| ID | Risk | Mitigation |
|---|---|---|
| API-R1 | The catch-all gateway route means a route without `require` is reachable by any signed-in user | CI route-walk test (C-16); `x-permission` in the spec diff |
| API-R2 | NFR-26 asks for p99 < 1 s, but 11 user routes call Stripe synchronously: `POST /checkout-sessions`, `GET /checkout-sessions/{id}` (when stale), `POST /public/checkout-sessions` (after the Turnstile check) and `GET /public/checkout-sessions/{id}` (when stale; 08 P2-14), `POST /setup-intents`, `POST /student-applications/{id}/setup-intents`, `PUT …/payment-method`, `POST /book-fees/{id}/checkout-sessions`, `GET /payment-methods`, `POST /billing-portal-sessions`, `POST /membership-applications/{id}/withdraw` (when a Checkout Session is open; 08 P2-44) (plus the 2 admin probe routes) | Owner decision (08 P2-15): these routes have their own target, p99 < 3 s; every other route keeps p99 < 1 s. Both are measured by `ApiLatency` per route class (04 §2.3) and by 07 T-LOAD-05 |
| API-R3 | Portal and API cut over together; a portal delay blocks cutover | Staging contract, `oasdiff` gate (R-3) |
| API-R4 | Default role mapping is my reading of FR-12 and legacy behaviour | Owner confirms (open question 2) |
| API-R5 | No per-client rate limit on an HTTP API | Login is required for writes; reserved concurrency; accepted |
| API-R6 | 202 operations add polling work for the portal | One generic shape; most screens can re-read the resource |
| API-R7 | `If-Match` adds client work and the first wrong 412 will confuse users | Only on resources with `version`; the spec documents it |

## Open Questions

| # | Question | Decides |
|---|---|---|
| 1 | (Resolved 2026-12-05, 08 P2-14: yes, one-time donations only; monthly needs an account.) Do guests donate without signing in? Today `POST /checkout/session` is public. An HTTP API authorizer cannot be optional, so guests need a separate `POST /v1/public/checkout-sessions` (rate-limited, email in the body) | C-16, §3.1 |
| 2 | (Resolved 2026-12-05, 08 P2-16: Committee = `content.manage` + `membership.review`, no `school.read`; Accounting as assumed.) Confirm the default role → permission map, mainly Committee (assumed `school.read`, `content.manage`, `membership.review`) and Accounting (assumed `school.aid`, `school.finance`) | §2 |
| 3 | (Moot after 08 P2-7: one school.) Can a parent belong to two schools? | – |
| 4 | (Moot after 08 P2-7: one school, so a discount has no level.) Are discounts defined per school or also at org level? | – |
| 5 | (Resolved 2026-12-05, 08 P2-15: yes; they have their own target, p99 < 3 s.) May the p99 < 1 s target (NFR-26) exclude routes that wait on Stripe? | API-R2 |
| 6 | (Resolved 2026-12-05 from the portal code, not an owner question: the portal walks every page and paginates in the browser (Sabeel-Platform origin/main `be62d041`, `src/platform/api/pagination.ts`; DataGrid pages of 25/50/100), and `total` only stops the walk, which `next_cursor: null` replaces. `include_total` stays optional. The portal's page size of 200 must drop to the API maximum of 100.) Does the portal need `total` counts beyond `include_total` on school lists? | C-11 |
| 7 | (Resolved 2026-12-05, 08 P2-28: added back as `PATCH /v1/categories/{category_id}`.) Dropping `PATCH /categories` (00 request) leaves no way to change a banner except delete and recreate. Keep it dropped? | §4.1 |
| 8 | (Resolved 2026-12-05, 08 P2-29: embedded.) Book-fee checkout is hosted today (0 uses in 30 days). Embedded is proposed so both Checkout paths match. Confirm | §3.6 |
| 9 | (Resolved 2026-12-05, 08 P2-30: yes, admin approval stays.) Is membership cancellation by approval still wanted (FR-7), or may members cancel directly? | §3.7 |

## Requests to other docs

Status after the 2026-11-15 review ([10-review-log.md](10-review-log.md)).

| Doc | Request | Status |
|---|---|---|
| 00-decisions | None that deviate. Note: cursors are unsigned, so no cursor key joins ADR-14 | Noted |
| 01-architecture | HTTP API: `ANY /v1/{proxy+}` with the JWT authorizer, plus 11 public routes with their own throttles (C-14), a custom domain with no stage name, CORS in the gateway (not in the app, because the preflight would hit the authorizer), the integration pointed at the published alias (SnapStart), `/docs` off in prod | Done in 01 §7 (API Gateway row) |
| 03-stripe | Match §3.1: `api`-key routes are checkout-sessions, setup-intents, payment-method attach and portal; everything else Stripe-writing goes through the outbox. `GET /v1/account` verification and the deactivation check run in the worker (decide whether `deactivate` can check synchronously, since the registry is local); `purpose` → registry mapping; `publishable_key` in every `client_secret` response; the `/stripe/events` status codes; `payment_provider_error` mapping | Done: 03 now uses the §3.1 names; deactivation is synchronous on the local mirror (00 ADR-06 e); error mapping in 06 §2.6 |
| 05-data-model | `idempotency_key` (user, method, path, key, request_hash, response, expires_at); `operation` as a view over the outbox; `version` on every mutable resource; `upload`; `discount` + program link; `product.min/max_amount_cents`; teacher record derived from a Teacher assignment; `stripe_event` readable by the API | Done in 05 (`upload` = `media_object`; money as `_minor`, see C-13) |
| Security | Permission list and default roles (§2); the 404-vs-403 rule; the route-walk test; org Dashboard roles | Open: no Security doc yet; carried in the 10-review-log hand-off register |
| Testing | `oasdiff` gate, schemathesis against the ASGI app, account-isolation suite (ADR-07 L6), idempotency replay and in-flight tests, signature test with `stripe trigger` | Done in 07 §4.2 |
| Ops/Monitoring | 5xx and p99 per route, 429 count, idempotency replays, operation failures, `rejected_*` events (ADR-13) | Done in 04 §2.3 – §2.6 (per-route cuts as saved Logs Insights queries) |
| Front end (R-3) | The §5 table | Other repo; carried in the 10-review-log hand-off register |
| Migration | Map legacy email keys to UUIDs; no API-level migration route | Done in 05 §9 |

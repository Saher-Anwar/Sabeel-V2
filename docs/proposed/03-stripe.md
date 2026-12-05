# 03 – Stripe (target design)

Everything here is **[PROPOSED]**. Binding: [00-decisions.md](00-decisions.md) ADR-04, ADR-06, ADR-07, ADR-11, ADR-13, ADR-14 (CR-1). Inputs: [../current/03-stripe.md](../current/03-stripe.md) (STR-n), [07-requirements](../current/07-requirements.md), [08-answers](../current/08-answers.md).
Stripe facts were read on 2026-11-14 from docs.stripe.com (`api/versioning`, `api/idempotent_requests`, `error-low-level`, `rate-limits`, `keys/organization-api-keys`, `context`, `event-destinations`, `api/v2/core/events/event-types`, `testing`) and from stripe-python `master` (`VERSION`, `stripe/_api_version.py`). Skills used: `stripe-best-practices`, `upgrade-stripe`.
Labels: [CONFIRMED] = seen in one of those sources · [INFERRED] = deduced (source given) · [UNKNOWN] = listed in Open Questions.
**No Stripe Connect anywhere:** no connected accounts, no OAuth, no `Stripe-Account` header (NFR-28). Every server call uses an organization key and `Stripe-Context` (CR-1).

## Decisions

| # | Decision [PROPOSED] | Rationale (1 line) | Addresses |
|---|---|---|---|
| D-1 | Embedded Checkout Sessions for every on-session payment. SetupIntent + Payment Element to save a card. PaymentIntents only for off-session charges. Billing Subscriptions and Invoices for recurring payments. Refunds and disputes are handled only in the Dashboard and mirrored here | Stripe's UI handles 3DS and keeps card data out of our scope; fits the ADR-06 key split | FR-2/3/5/6/9, NFR-20, STR-17, STR-21 |
| D-2 | `Stripe-Version: 2026-10-28.endive` on every call. stripe-python pinned to the release whose built-in version equals that | It is the current GA version [CONFIRMED, versioning page]. One version everywhere | STR-5, STR-23 |
| D-3 | Only the adapter calls Stripe. `stripe_for(ref)` always sets `Stripe-Context` and `Stripe-Version`, and only for `active` registry rows | CR-1 plus the ADR-07 isolation layers | NFR-29, NFR-30, STR-11, STR-13 |
| D-4 | Stripe owns the payment outcome. Postgres holds a mirror plus our own state machines (§4). Transitions only move forward and happen under a row lock | Mirrors converge, and stale data cannot roll state back | STR-2, STR-4, STR-18, NFR-12 |
| D-5 | Write the local row first, then call Stripe with `Idempotency-Key = sbl:{env}:{op}:{local_id}:{gen}`. Request parameters are frozen on the row | Retries are safe, and parameters cannot drift between retries | STR-8/9/10/30, NFR-23, API-11, DM-2, DM-3 |
| D-6 | Events: org destination (ADR-13) → `stripe_event` dedup on the PK → SQS **FIFO** grouped by account + Stripe object → the worker re-fetches the object | Each object is processed in order, and Stripe gets a fast 200 | FR-16, STR-6, STR-7, STR-18 |
| D-7 | Every side effect goes through a row with a unique `dedupe_key` written in the same transaction: Stripe writes and domain effects (receipt, enrolment or membership grant) through the `outbox`; emails and staff alerts through `notification` rows (04 N-1, 05 Requests (c)) | Each effect happens exactly once in the DB | STR-6, STR-19, STR-20, DM-11, DM-13, DM-14 |
| D-8 | A redirect never changes state. The client polls `GET /v1/checkout-sessions/{id}` (02 §3.1; `id` = the attempt id), which can run the same sync as the worker | The return page may never load | STR-15 |
| D-9 | Daily reconciliation for every account, also on demand, including an event gap-fill. It fixes forward transitions automatically and raises an alert for anything else | Covers lost events and drift | STR-2/3/4, MON-3, FR-8 |
| D-10 | Dunning uses Stripe Smart Retries (the owner kept the default), and the app sends the emails with a link to Stripe's hosted invoice page | Q-5: Stripe sends no customer emails | STR-16, STR-17 |
| D-11 | Never pass `payment_method_types`. The allowed methods come from a Payment Method Configuration on each account: card, Apple Pay, Google Pay and Link only, no bank debit (owner, 08 P2-31) | Dynamic payment methods (stripe-best-practices) | STR-24 |
| D-12 | No local ledger. Totals and receipts are computed from attempts, refunds and disputes | Stripe is the money ledger | DM-13 |
| D-13 | Stripe Tax stays off (no `automatic_tax`, no product tax codes): no GST/HST on any product, as today (owner, 08 P2-35) | No tax registration exists, and the owner keeps the fees untaxed (R-S9) | stripe-best-practices tax rule |

## 1. Stripe objects per use case

| # | Use case | Account (`purpose`) | Stripe objects | Called by (key) | Local record | Issues |
|---|---|---|---|---|---|---|
| U-1 | One-time donation, any amount (FR-6) | `donations` | Customer · Checkout `mode=payment` (embedded) with inline `price_data` on the registered Product · PaymentIntent (created by Checkout). **Guest (08 P2-14):** `POST /v1/public/checkout-sessions` after a Turnstile check; no Customer (`customer_creation=if_required`), `customer_email` from the request, `billing_address_collection=required` for the CRA receipt | `api` | `payment_attempt` `donation` (guest: `guest_email`, no payer) | STR-11, STR-15 |
| U-2 | Recurring donation, any amount (FR-6); signed-in donors only (08 P2-14) | `donations` | Checkout `mode=subscription` with recurring `price_data` · Subscription · Invoice | `api`. Amount changes: `worker` via the outbox | attempt → `stripe_subscription` | API-8 |
| U-3 | Scheduled donation on set dates (FR-6) | `donations` | SetupIntent (Payment Element) · one PaymentIntent per date (`confirm`, `off_session`) | `api` (setup) · `worker` (charge) | attempt `setup`; attempt `scheduled_donation` per schedule item | STR-10, STR-14 |
| U-4 | Membership (FR-9) | `membership` | Checkout `mode=subscription` with the registered Price · Subscription · Invoice | `api` | attempt → `stripe_subscription` (`origin=app`) | STR-11, C-1 |
| U-5 | Card on file for a school application (FR-2) | school | Customer · SetupIntent `usage=off_session` (Payment Element) | `api` | attempt `setup`; the application stores the `pm_` | STR-24 |
| U-6 | Book fee charged at approval (FR-5) | school | PaymentIntent (`confirm`, `off_session`, saved PM) | `worker` via the outbox | attempt `book_fee_offsession` | STR-8, STR-17, STR-22 |
| U-7 | Book fee paid by the parent (FR-3) | school | Checkout `mode=payment` with the amount from the DB | `api` | attempt `book_fee_checkout` | STR-22 |
| U-8 | Tuition (FR-3, FR-5) | school | Subscription (`off_session=true`, `payment_behavior=allow_incomplete`, `default_payment_method`, billing anchored on the 1st, `discounts`) · Invoice | `worker` via the outbox. A deferred start is queued by `jobs` | `stripe_subscription` | STR-8, STR-9, STR-17 |
| U-9 | Discounts (FR-10) | any | Coupon (deterministic ID, as today) · Subscription `discounts` update | `worker` via the outbox | discount configuration (05) | DM-11 |
| U-10 | Catalogue: programs, products, membership price (FR-4, FR-7) | per purpose | Product · Price (create the new Price, then archive the old one) | `worker` via the outbox | product and program rows hold the `prod_` and `price_` IDs | STR-31, STR-33 |
| U-11 | Self-service billing (FR-6) | `donations`, `membership` | Customer portal session: payment-method update and invoice history on, cancel off (as configured on `programs` today) | `api`. The customer comes from the JWT, never from the body | – | STR-12 |
| U-12 | Cancellation (FR-5, FR-6) | any | Subscription update (`cancel_at_period_end`) or cancel | `worker` via the outbox, after approval | `cancellation_request` (05) + the subscription's flag | STR-20 |
| U-13 | Refund | any | Refund, Charge | Staff in the Dashboard; mirrored here | `refund` | STR-21 |
| U-14 | Dispute | any | Dispute | Stripe raises it, staff respond in the Dashboard; mirrored here | `dispute` | STR-21 |
| U-15 | CRA receipt, for app-created donations only (Q-3) | `donations` | none; amounts come from the mirrored PaymentIntent or Invoice. A guest receipt takes the donor name and address from the Checkout billing details and goes to `guest_email` (08 P2-14) | `worker` via the outbox | `tax_receipt` (05) | STR-6, DM-14 |

**Rules for every call.**
- **Amounts:** the server sets every amount: products, programs and book fees come from Postgres. A donation amount is bounded by the product's `min`/`max` and must be in `cad` (STR-11, STR-25, API-6, API-8).
- **Customers:** one per `(account, app_user)`, created by `api` with the `cus_create` key (STR-30).
- **Metadata:** `sabeel_ref=<table>:<uuid>` and `env` only, with no PII (STR-27). Event handlers match local rows by the Stripe IDs stored on them. `sabeel_ref` is only a fallback, used to resolve unknown outcomes and to detect orphans (stripe-best-practices).
- **Checkout:** sessions send `integration_identifier = sabeel-<flow>-<8 random letters, fixed per flow>`.
- **Never used:** the Charges API, Sources, Tokens, the Card Element, `payment_method_types`, `Stripe-Account`, global `stripe.api_key` (STR-23).

## 2. API version and upgrade process

| Item | Value |
|---|---|
| Version | `2026-10-28.endive`, the "current version" on docs.stripe.com/api/versioning (2026-11-14) [CONFIRMED]; equals ADR-06 (b) |
| SDK | `stripe` (Python), pinned exactly in `uv.lock` to the release whose `_ApiVersion.CURRENT` equals the pin. `master` is 17.0.0, which pins `2026-10-28.endive` [CONFIRMED, raw GitHub] |
| Where it is set | One constant `STRIPE_VERSION` in the adapter, sent on every request. Only `StripeClient` instances are used |
| CI gates | The constant must equal the SDK's built-in version. A recording transport asserts `Stripe-Version` and `Stripe-Context` on every request (ADR-06 c). The build fails on `payment_method_types`, `Stripe-Account` or `stripe.api_key` |
| Events | Thin and unversioned (ADR-13), so an upgrade never touches the destination |
| Stripe.js | `endive` (front end, R-3) |
| Account default versions (Workbench) | Unused by the app and left unchanged, because GiveWP and WordPress may depend on them (00 OQ-8). This makes 03 Open Question #1 (the Q-5 sub-question) irrelevant |

**Upgrade process** (`upgrade-stripe`):
1. Take monthly endive releases at most quarterly, and each new major within 6 months.
2. Read the changelog for Payments, Billing and Checkout between the two versions.
3. Bump the SDK and the constant in one PR. CI runs the org-sandbox suite (the three app accounts) and the thin-event contract tests (`stripe trigger`).
4. Soak in staging for at least 7 days with reconciliation green.
5. Deploy to prod. Rollback is a redeploy of the previous artifact: the version is sent per request, so nothing in Workbench changes.

Stripe IDs are stored as `varchar(255)`, case-sensitive (the `upgrade-stripe` checklist).

## 3. Account access (CR-1)

### 3.1 Per-account client

```
# app/adapters/stripe/: the only package allowed to import stripe (import-lint, ADR-06 c); stripe_for() = StripeGateway.call (06 §2.4)
STRIPE_VERSION = "2026-10-28.endive"
def stripe_for(ref: StripeAccountRef, op: str) -> ScopedStripe:
    acct = registry.get(ref.id)                                  # Postgres, cached <= 60 s
    ok = (acct.status == "active"
          or (acct.status == "pending" and op in VERIFY_OPS)       # account_retrieve, seti_create/seti_cancel for the pk probe
          or (acct.status == "deactivated" and op in CLEANUP_OPS)) # cs_expire, pi_cancel (ADR-06 e)
    if not ok or acct.livemode != ENV_LIVEMODE: raise AccountNotActive(ref)
    key = secret(ROLE_KEY[lambda_role()])                        # api role -> org-key-api; worker/jobs -> org-key-worker
    client = StripeClient(key, stripe_version=STRIPE_VERSION, max_network_retries=2)
    return ScopedStripe(client, stripe_context=acct.stripe_account_id)   # added to every request
# ScopedStripe: refuses a POST without an Idempotency-Key; on 401 reloads the secret once and retries once;
# strips headers from errors; never logs client_secret. stripe_org(): context-free, allow-list = event-destination read.
```

### 3.2 Key permissions (refines ADR-06 a; the final set is the smallest that passes the CI org-sandbox suite, added only when a call returns 403)

| Resource | `api` | `worker` | Calls |
|---|---|---|---|
| Checkout Sessions | W | R | create; retrieve (for polling and to return an open session's `client_secret` again); expire (when a session is superseded or the account deactivated) · reconciliation |
| Customers | W | W | create (`api`); update the default PM (`worker`) |
| SetupIntents | W | R | U-3, U-5, the pk probe (§3.4) · event fetch |
| Customer portal | W | – | U-11 |
| PaymentMethods | R | R | list the caller's own cards; ≥ 90-day expiry check |
| Products, Prices | R | W | U-10; recurring `price_data` |
| Coupons, PaymentIntents, Subscriptions | – | W | U-3, U-6, U-8, U-9, U-12; cancel a superseded PaymentIntent |
| Invoices, Charges, Refunds, Disputes, Events (v2) | – | R | event fetch, reconciliation, gap-fill |
| Radar early fraud warnings | – | R | **added** for `v1.radar.early_fraud_warning.created` (Requests) |
| Accounts; Event destinations | – | R | `GET /v1/account` checks; the 15-minute destination health check (org level, no context) |
| Never, on either key | refund writes, payouts, transfers, balance, account settings, API keys, webhook or destination writes, Connect, Issuing, Treasury | | ADR-06 |

### 3.3 Account enforcement (implements ADR-07 c)

| # | Rule | Enforced by | On violation |
|---|---|---|---|
| E-1 | The account is derived on the server from the subject's purpose: tuition and book fees use the active `school` account, donations use `donations`, membership uses `membership` (one school, 08 P2-7) | Resolver in the payments module; no request field names an account | Not possible: there is no input to tamper with |
| E-2 | Only `active` rows in the environment's mode reach Stripe | `stripe_for` | `AccountNotActive` → 409 "payments unavailable"; that account's outbox rows are `paused` |
| E-3 | A row stays bound to the account it was created on | `stripe_account_ref` FK and the `(…, stripe_account_ref)` parent links (ADR-07 layer 4, 05 §3); the worker uses the ref stored on the row | DB error and alarm |
| E-4 | An event acts only on rows of its own account | Lookup by `(stripe_account_ref, stripe_object_id)`, with the ref taken from the verified `context` | Event `ignored`. If `metadata.sabeel_ref` names a row on another account, `cross_account` security alarm |
| E-5 | Customers belong to one account | `UNIQUE (stripe_account_ref, app_user_id)` | The existing customer is reused |
| E-6 | Staff act only within their role | Deny-by-default RBAC (ADR-08) | 403 |

### 3.4 Account registration, verification, deactivation

The worker verifies a `pending` row with `GET /v1/account` under its context (outbox op `account_verify`). The admin UI then runs the publishable-key probe through `POST /v1/admin/stripe-accounts/{id}/probe` and `…/confirm-probe` (02 §3.1, diagram §11.7). The row becomes `active` when both have passed (`verified_at` and `pk_verified_at` set).

| Check | Pass condition | On failure the row stays `pending` with reason |
|---|---|---|
| Org membership | 200 under the org key, which implies the account is in the org [INFERRED, ADR-06 e] | `not_in_org` (error shape [UNKNOWN], OQ-S6) |
| Identity | `id` equals the registered `acct_` | `id_mismatch` |
| Mode | The environment's org key, and `pk_live_` in prod or `pk_test_` elsewhere. Mode is checked this way because the v1 Account object has no `livemode` field [INFERRED] | `mode_mismatch` |
| Can charge, country, currency | `charges_enabled`, `country = CA`, `default_currency = cad` | `charges_disabled` / `country` / `currency` |
| Uniqueness | At most 1 active row per purpose (ADR-07 b) | `duplicate` |
| `pk_` belongs to the account | `api` creates a SetupIntent under the context; the browser retrieves it with the registered `pk_`; `api` then cancels it | `pk_mismatch` |
| Dashboard checklist (manual) | Payment Method Configuration set to card, Apple Pay, Google Pay and Link (08 P2-31); "after all retries fail": schools "mark the subscription as unpaid", donations and programs "cancel the subscription" (08 P2-32, P2-33); portal default configuration, Stripe customer emails off (Q-5) | recorded by the org admin |

- **Health:** reconciliation calls `GET /v1/account` daily for each account. After 3 consecutive auth, permission or not-found failures (5xx and 429 don't count), the account goes `active → pending` (`unreachable`) and an alarm fires.
- **Deactivation** (ADR-06 e, `POST /v1/admin/stripe-accounts/{id}/deactivate`, synchronous):
  1. `api` counts the account's live subscriptions in the local mirror (complete within 24 h through R-3). If any exist and `acknowledge_open_subscriptions` is false, it answers 409 `open_subscriptions` with the count and changes nothing.
  2. One transaction: status `deactivated`, the account's outbox rows `paused` (except `pi_cancel`), open checkout attempts `canceled`, outbox `pi_cancel` rows for off-session PaymentIntents in `requires_action`.
  3. After commit, `api` expires the open Checkout Sessions (`cs_expire`, a clean-up op). A session it fails to expire lapses within 24 h; a payment completed on it arrives as `rejected_deactivated` and alerts (F-29).

### 3.5 Key rotation and removal of stored per-account keys

- **Rotation** (ADR-14, §11.8) has no downtime: Stripe keeps the old key valid during the grace period, Lambdas reload the secret within 5 minutes, and a 401 forces a reload.
- **Signing secret:** "Roll secret" with up to 7 days of overlap. Stripe signs with both secrets, so either cached value verifies.
- **Removing the legacy per-account keys** (ADR-06 e, ADR-12):
  1. The ETL never reads the 5 key fields of `prod-payment-accounts`.
  2. A post-ETL gate scans every text column for `sk_live_`, `sk_test_`, `rk_live_`, `rk_test_`, `sk_org_` and `whsec_`, and must find 0.
  3. The registry is seeded with `acct_` and `pk_` only.
  4. The org destination is enabled before the legacy endpoints are disabled; dedup by event ID absorbs the overlap.
  5. Events are replayed per account from the freeze start.
  6. Every legacy key is rolled with expiry 24 hours later: a grace period for GiveWP to switch keys (00 OQ-8), not a rollback window. There is no going back to the old system (08 P2-8).
  7. The DynamoDB items, the `StripeCredentials` secret and the KMS alias are deleted when the rolled keys expire, after the legacy backup has been verified (STR-1, STR-13, STR-26, ARC-1, ARC-17, NFR-18).

## 4. Source of truth and local state machines

| Fact | Owner | Local copy |
|---|---|---|
| Whether money moved: payment, refund, dispute outcome, subscription status | **Stripe** | Mirror, written only from objects re-fetched from Stripe |
| What we intended: purpose, payer, expected amount, subject | Postgres | – |
| Which account a row belongs to | Postgres (registry) | – |
| Which effects are done: receipt number, emails, grants | Postgres (outbox and domain rows) | – |

**Transition rule** (every handler, the reconciliation job and the poll):

```
apply(row, obj):                          # caller holds the row lock
  target = MAP[row.kind](obj)              # e.g. session complete + payment_status paid -> succeeded
  if target == row.status: return          # duplicate or replay: no-op
  if target not in ALLOWED[row.status]:    # stale or illegal: no-op, metric; alarm if row terminal and Stripe disagrees
      return
  check amount/currency vs row.stripe_request; mismatch -> needs_review, hold effects
  row.status = target; row.version += 1; insert outbox effects for (row.kind, target)
```

**Payment attempt** (`kind=setup` uses the same machine with no amount; refunded and disputed amounts are counters fed by the refund and dispute machines):

```mermaid
stateDiagram-v2
    [*] --> pending: row, key and frozen params committed
    pending --> open: Stripe object created, id stored
    pending --> failed: 402 decline on create-and-confirm
    pending --> requires_action: 402 authentication_required
    pending --> canceled: proven not created and subject closed
    open --> requires_action: 3DS needed
    open --> processing: async payment method
    open --> succeeded: paid
    open --> failed: off-session decline or async failure
    open --> canceled: session expired or superseded
    requires_action --> open: authentication failed, payer can retry in Checkout
    requires_action --> processing
    requires_action --> succeeded
    requires_action --> canceled: superseded or 7 days passed
    processing --> succeeded
    processing --> failed
    succeeded --> [*]
    failed --> [*]
    canceled --> [*]
```

**Subscription** (`cancel_at_period_end` is a flag, not a state; the raw Stripe status is kept in `stripe_status`):

```mermaid
stateDiagram-v2
    [*] --> scheduled: tuition approved, starts later
    [*] --> creating: outbox sub_create
    [*] --> active: Checkout subscription completed
    [*] --> incomplete: first invoice unpaid at creation
    scheduled --> creating: start_on reached
    scheduled --> canceled: withdrawn before start
    creating --> active
    creating --> incomplete: first invoice needs action or failed
    incomplete --> active: paid within 23 h
    incomplete --> incomplete_expired
    active --> past_due: renewal payment failed
    past_due --> active: Smart Retry or payer paid
    past_due --> unpaid: retries exhausted, account setting
    past_due --> canceled: retries exhausted, account setting
    unpaid --> active: invoice paid
    unpaid --> canceled
    active --> canceled: approved cancellation, Dashboard or period end
    canceled --> [*]
    incomplete_expired --> [*]
```

**Refund** (created only in the Dashboard; mirrored):

```mermaid
stateDiagram-v2
    [*] --> pending: refund seen
    [*] --> succeeded: card refund settles at once
    pending --> requires_action: method needs customer input
    requires_action --> pending
    pending --> succeeded
    pending --> failed
    pending --> canceled
    succeeded --> failed: returned by the bank, rare
    succeeded --> [*]
    failed --> [*]
    canceled --> [*]
```

**Dispute** (any status Stripe adds later is stored raw and raises an alert):

```mermaid
stateDiagram-v2
    [*] --> warning_needs_response: inquiry
    [*] --> needs_response: chargeback
    warning_needs_response --> warning_under_review: evidence sent
    warning_needs_response --> warning_closed
    warning_under_review --> warning_closed
    warning_needs_response --> needs_response: escalated
    warning_under_review --> needs_response: escalated
    needs_response --> under_review: evidence sent in Dashboard
    needs_response --> lost: accepted or due date passed
    under_review --> won
    under_review --> lost
    won --> [*]
    lost --> [*]
    warning_closed --> [*]
```

**Stripe account registry row** (ADR-07 b, plus one automatic transition, `unreachable`, see Requests):

```mermaid
stateDiagram-v2
    [*] --> pending: org admin registers acct_ and pk_
    pending --> active: all checks in 3.4 pass
    pending --> pending: a check fails, reason stored
    active --> pending: 3 failed health checks, unreachable
    active --> deactivated: org admin confirms with open-subscription count
    deactivated --> pending: reactivation requested, verify again
```

## 5. Write path

**Idempotency key:** `sbl:{env}:{op}:{local_uuid}:{gen}`, for example `sbl:prod:pi_create:0b6c…:0`.
- **Size and content:** at most 80 characters, with no PII (the docs advise against it).
- **`op`:** one of `cus_create`, `cs_create`, `cs_expire`, `seti_create`, `seti_cancel`, `pi_create`, `pi_cancel`, `sub_create`, `sub_update`, `sub_cancel`, `product_create`, `price_create`, `price_archive`, `coupon_create`, `portal_create`. These are the write members of the `Op` enum (06 §2.3); reads (`account_retrieve`, `destination_read`, object fetches) carry no key.
- **`local_uuid`:** the ID of the attempt or outbox row.
- **`gen`:** starts at 0 and increases only once the previous call has been proven not executed (table below).
- **Frozen parameters:** the request is frozen in `stripe_request`/`payload` (jsonb) at commit and resent unchanged on every retry. No timestamps go into it.

1. **One transaction:** lock the subject (`FOR UPDATE` on the book fee, schedule item, or product + payer). If a live attempt exists, return it (double submit). Otherwise insert the attempt as `pending` with its key and frozen parameters, plus an outbox row for worker operations. Commit.
2. **Stripe call, outside any transaction.** `api` makes the call inline for Customer, Checkout Session, SetupIntent and portal. The worker makes it for outbox operations.
3. **One transaction:** `UPDATE … SET stripe_*_id = …, status = map(obj) WHERE id = :id AND status = 'pending'`.

| Stripe result | Meaning [CONFIRMED, error-low-level and idempotent_requests] | Action | Key |
|---|---|---|---|
| 2xx | Done | Store the IDs and map the status | – |
| 402 card error (off-session) | The PaymentIntent exists: declined or needs authentication | Store the `pi_` from the error; status `failed` or `requires_action` | – |
| Network error or timeout | Outcome unknown | Retry with the same key and parameters, with backoff, for at most 23 h | Same |
| 409 | The first request with this key is still running | Wait, then retry | Same |
| 429 or `lock_timeout` | Not executed and not cached | SDK retry, then SQS visibility backoff | Same |
| 5xx | Indeterminate; the response is cached for this key | After 5 min, look up by customer, `created` window and `metadata.sabeel_ref`. Found → link it. Not found → `gen+1`, but only if the subject is still due, otherwise `canceled` | New key only after "not found" |
| No answer after 23 h | The key may be pruned after 24 h | Same lookup as for a 5xx | New key only after "not found" |
| 400 `idempotency_error` (same key, different parameters) | Our bug: parameters changed | No retry and no new key. Row → `dead`, high alarm. Fix the code, then reconcile by hand (Stripe request log by key) | – |
| Other 400, or 404 | Invalid request | `dead` + alarm | – |
| 401 | Key revoked or rotated | Reload the secret once. Still 401 → `paused` + P1 alarm | Same |
| 403 | Permission missing; not executed, so not cached | `dead` + alarm. Can be retried with the same key after the fix, within 24 h | Same |

`api` inline calls: after the SDK's 2 retries, `api` answers `503 Retry-After`, and the attempt stays `pending`.
- The client retries with the same `Idempotency-Key` header, so it gets the same attempt and therefore the same Stripe key (client keys are the API doc's concern).
- An abandoned `pending` attempt is resolved after 24 h by reconciliation R-6.

## 6. Event path

| Aspect | Decision |
|---|---|
| Ingestion | ADR-13: `POST /v1/stripe/events` on `api`, no JWT authorizer, route throttle, raw body kept. `parse_event_notification` checks the signature, reading the header case-insensitively (STR-28). Then `context` must match `^acct_[A-Za-z0-9]+$`, `livemode` must match the environment, and the registry row must be active |
| Persist | `INSERT INTO stripe_event (id PK, …, raw notification) ON CONFLICT DO NOTHING`. Rejections are stored with `status = rejected_<reason>`. Only IDs are stored (thin payloads carry no PII) |
| Queue | SQS **FIFO** `stripe-events.fifo` with `MessageGroupId = {account_ref}:{related_object.id}` and `MessageDeduplicationId = evt_ id`, plus a FIFO DLQ (`maxReceiveCount` 5, alarm). If the send fails, the reply is still 200: a `jobs` sweeper runs every 5 min and enqueues `received` rows older than 2 min |
| Reply to Stripe | **200** once the row is committed, rejections included. **400** only when the signature fails. **503** only when Postgres is unreachable, so that Stripe retries (for up to 3 days in live mode [CONFIRMED]). Handler errors never reach Stripe (STR-2, STR-3, STR-7) |
| Ordering | Stripe does not guarantee order [CONFIRMED]. FIFO serialises processing per object. Correctness comes from re-fetching under a row lock and applying only forward transitions (§4) |
| Worker | Batch 5 (01 §4), `ReportBatchItemFailures` with the FIFO processor (06 §3), visibility backoff 30 s × 2ⁿ. Inside one transaction: lock the `stripe_event` row and the local row with `FOR UPDATE`, or with `pg_advisory_xact_lock(hash(account_ref, object_id))` when no row exists yet. Fetch the related object under that context (a GET only, so no money moves inside the transaction), `apply`, insert outbox rows, set the event to `processed`. `lock_timeout` 5 s |
| Objects we did not create | No local row and no `sabeel_ref` → `ignored` (GiveWP, WordPress; STR-32). On the `membership` account, the legacy WordPress-form subscriptions are linked once during cutover (`origin=external`, matched by customer email and confirmed by an admin). After cutover, a subscription there without `sabeel_ref` is mirrored as `origin=external`, raises a finding and grants no membership (ADR-13, 08 P2-2) |
| Retention | `stripe_event` rows are kept for 13 months, the same as Stripe's event summaries |

## 7. Status for the client (redirects are not trusted)

- **Return URL:** carries only `attempt_id`. The page polls `GET /v1/checkout-sessions/{id}` (owner check; guests: `GET /v1/public/checkout-sessions/{id}`, status only, 08 P2-14) every 1–2 s for up to 30 s. After that it shows "processing, we'll email you".
- **Poll-triggered sync:** if the attempt is not terminal and `last_synced_at` is more than 5 s old, `api` runs `sync_attempt()` on the Checkout Session. This is the same lock, fetch and `apply` code the worker runs. Attempts backed by a PaymentIntent are synced only by the worker.
- **No push channel:** no requirement needs one.

## 8. Side effects through the outbox

| Rule | Value |
|---|---|
| Written | In the same transaction as the state change that causes it |
| `dedupe_key` (UNIQUE) | e.g. `receipt:attempt:{id}`, `receipt:invoice:{in_}`, `receipt_void:refund:{id}`, `grant:membership:{sub}:{period_end}`, `enrol:activate:{enrollment}`. Emails use the `notification.dedupe_key` (e.g. `payment.failed_renewal:invoice:{in_}:{attempt_count}`, 04 N-1) |
| Kinds | `stripe_call` (worker key) · `domain` (enrolment activation, placement, account verification, membership grant or end, book-fee status, receipt issue or void). Emails and staff alerts are `notification` rows, not outbox rows (05 `ck_outbox_kind`, 04 §1.3) |
| Delivery | SQS FIFO `outbox.fifo`. Group = the aggregate (`sub:{id}`, `book_fee:{id}`); otherwise the row ID. Same sweeper as §6 (`outbox-sweeper`) |
| Exactly once | A `domain` effect commits together with `status = done`, so it happens exactly once. A `stripe_call` is idempotent by its key. Emails: 04 N-3 (a crash between SES and the commit can resend one identical copy, R-S3) |
| Failure | Short retries: SQS redelivery (≤ 5 receives, then the FIFO DLQ). A retry due later (F-07, F-09, F-11) sets `next_attempt_at`, acknowledges the message, and the sweeper re-enqueues it when due. `dead` after 8 attempts or a non-retryable error, with the `outbox-dead` alarm (04 §2.4). `paused` while the account is not `active` (except `pi_cancel`) |

## 9. Reconciliation

Runs daily at 03:30 `America/Halifax` (Scheduler, ADR-04) for every `active` account. It can also be run on demand (`POST /v1/admin/stripe-accounts/{id}/reconcile`) and after incidents. Findings are stored in `reconciliation_finding`, without PII.

| # | Check | Stripe calls per account | Fixed automatically | Raises an alert |
|---|---|---|---|---|
| R-1 | Event gap-fill | `GET /v2/core/events` from the watermark minus 48 h, enabled types only | Insert missing `stripe_event` rows (`source = reconcile`) and enqueue them | Any missing event, which means delivery is broken |
| R-2 | Local rows not terminal after 1 h (attempts, subscriptions, refunds, disputes) | Retrieve each | Forward transitions, through the same `apply` | Backward differences (local terminal, Stripe not) |
| R-3 | Live subscriptions | List the non-canceled ones | Create or link mirror rows through `sabeel_ref`; mirror subscriptions without `sabeel_ref` on the membership account as `origin=external`, with no membership grant (08 P2-2) | A Stripe subscription whose `sabeel_ref` does not resolve; a locally live one missing in Stripe |
| R-4 | Charges, refunds, disputes created in the last 3 days | 3 lists | Upsert refund and dispute rows, linked by charge | A charge with `sabeel_ref` but no attempt; 2 succeeded attempts for one subject (STR-22) |
| R-5 | Amount and currency | – (from R-2 and R-4) | – | Any mismatch (`needs_review`) |
| R-6 | `pending` attempts with no Stripe ID after 24 h | List by customer and creation window | Link by `sabeel_ref`, or set `canceled` | – |
| R-7 | Outbox | – | Re-enqueue `pending` rows older than 5 min | `dead` rows; `pending` rows older than 15 min |
| R-8 | Account health | `GET /v1/account` | After 3 failures in a row → `pending` | Every failure |
| R-9 | Rejected events | – | – | `rejected_unknown_account` > 0 (ADR-13) |

Read budget: about 10–50 reads per account per day. Stripe allows at least 10,000 reads per month per account, and 500 per transaction [CONFIRMED, rate-limits].

## 10. Events subscribed (final `enabled_events`, all thin `v1.*`)

All 22 types exist in the thin catalog [CONFIRMED 2026-11-14]. ADR-13 had 16; this list adds 6: `payment_intent.processing`, `setup_intent.setup_failed`, `refund.updated`, `charge.dispute.updated`, `charge.dispute.closed` and `radar.early_fraud_warning.created`. If a type arrives that is not in the list, the event is marked `ignored` and an alarm fires.

| Event | Why | Handler effect |
|---|---|---|
| `checkout.session.completed` | Checkout finished | `payment_status` is `paid` or `no_payment_required` → `succeeded`, otherwise `processing`. In subscription mode, create the `stripe_subscription` mirror. Outbox: receipt, grant; notification: payer email (STR-15) |
| `checkout.session.async_payment_succeeded` | Delayed payment method settled | `processing` → `succeeded`, plus the effects |
| `checkout.session.async_payment_failed` | Delayed payment method failed | → `failed`; email the payer |
| `checkout.session.expired` | Session abandoned | → `canceled` |
| `payment_intent.succeeded` | Off-session charge (U-3, U-6) | → `succeeded`, plus the effects. PaymentIntents owned by a Checkout Session or an Invoice → `ignored`, because their session or invoice event handles them |
| `payment_intent.payment_failed` | Decline | Off-session → `failed` and email the payer. Checkout → store the last error only |
| `payment_intent.requires_action` | 3DS needed off-session | → `requires_action`; email a pay-now link (STR-17) |
| `payment_intent.processing` | Pre-authorized debit or another delayed method | → `processing` |
| `setup_intent.succeeded` | Card saved | `setup` → `succeeded`; store the `pm_` with brand, last 4 digits and expiry |
| `setup_intent.setup_failed` | Saving the card failed | → `failed`; the application's payment method is marked invalid |
| `customer.subscription.created` | New subscription | Upsert the mirror |
| `customer.subscription.updated` | Renewal period, `past_due`, `unpaid`, cancel at period end | Mirror status and period; grant or end membership; tuition delinquency notice (STR-2) |
| `customer.subscription.deleted` | Subscription ended | → `canceled`; membership ends; notify the school admin (STR-4, DM-5) |
| `invoice.paid` | Renewal paid | Set `last_paid_at`; receipt for an app-created recurring donation; clear dunning |
| `invoice.payment_failed` | Dunning | Email the payer once per (invoice, `attempt_count`) with the hosted invoice URL (STR-16) |
| `invoice.payment_action_required` | 3DS on a renewal or a first invoice | Email the hosted invoice URL (STR-17) |
| `charge.refunded` | Full or partial refund | Upsert the charge's refunds; update `amount_refunded`; outbox: void or replace the receipt, book-fee status; notification: payer email (STR-21) |
| `refund.updated` | Refund status changed | Refund state machine; `failed` → alert staff and reverse the effects |
| `charge.dispute.created` | Dispute opened | `dispute` row; alert staff with `evidence_due_by`; hold the receipt |
| `charge.dispute.updated` | Dispute status changed | Dispute state machine |
| `charge.dispute.closed` | Won, lost, or inquiry closed | Won → release the hold. Lost → void the receipt, book fee `disputed_lost`, note to staff |
| `radar.early_fraud_warning.created` | Likely fraud | Alert staff to consider a refund before a dispute (stripe-best-practices) |

## 11. Sequence diagrams

### 11.1 One-time payment, including 3DS (`requires_action`)

```mermaid
sequenceDiagram
    autonumber
    participant C as Browser (portal + Stripe.js)
    participant A as api Lambda
    participant DB as Postgres
    participant S as Stripe (donations account)
    participant W as Event path + worker
    C->>A: POST /v1/checkout-sessions {product_id, amount_cents} + Idempotency-Key
    A->>DB: tx: bounds (min, max, cad), lock subject, reuse live attempt or insert pending + frozen params
    A->>S: get or create Customer (key sbl:prod:cus_create:ID:0)
    A->>S: POST /v1/checkout/sessions embedded, price_data, metadata.sabeel_ref (key sbl:prod:cs_create:ID:0)
    alt timeout or 5xx after SDK retries
        A-->>C: 503 Retry-After, attempt stays pending
        C->>A: same POST with the same Idempotency-Key, so the same Stripe key
    end
    S-->>A: cs_ id + client_secret
    A->>DB: attempt open, cs_ id stored (guard status = pending)
    A-->>C: 201 {id = attempt id, client_secret, publishable_key}
    C->>S: card details typed into the Stripe iframe, never reach AWS
    S-->>C: 3DS challenge (requires_action handled inside Checkout)
    C->>S: payer authenticates
    S-->>C: redirect to return_url?attempt=ID (not trusted)
    loop every 1-2 s for up to 30 s
        C->>A: GET /v1/checkout-sessions/ID
        A->>DB: read status, sync the session if older than 5 s
        A-->>C: open, processing, succeeded or failed
    end
    S->>W: v1.checkout.session.completed (thin)
    W->>S: retrieve session (payment_status)
    W->>DB: one tx: attempt succeeded + outbox receipt + notification row
    Note over A,W: Off-session variant (book fee at approval): worker POST /v1/payment_intents confirm + off_session<br/>402 authentication_required → attempt requires_action → email a pay-now link<br/>payer opens a new Checkout attempt → old attempt canceled, its PaymentIntent canceled through the outbox
```

### 11.2 Subscription lifecycle with renewal failure and dunning (tuition)

```mermaid
sequenceDiagram
    autonumber
    participant AD as School admin
    participant A as api
    participant DB as Postgres
    participant J as jobs (Scheduler)
    participant W as worker
    participant S as Stripe (school account)
    participant P as Parent
    AD->>A: approve application
    A->>DB: tx: enrollment, subscription scheduled (start_on) or creating + outbox sub_create
    J->>DB: daily: scheduled rows whose start_on is reached → creating + outbox sub_create
    W->>S: POST /v1/subscriptions off_session, allow_incomplete, default PM, discounts (key sbl:prod:sub_create:ID:0)
    alt first invoice needs 3DS
        S-->>W: status incomplete
        W->>DB: incomplete + notification row with the hosted invoice link
        P->>S: authenticates on the hosted invoice page within 23 h
    end
    S-->>W: v1.customer.subscription.updated via the event path → re-fetch → active
    Note over S: monthly renewal
    S->>S: renewal charge fails, Smart Retries scheduled
    S-->>W: v1.invoice.payment_failed
    W->>DB: past_due + notification row (dedupe on invoice + attempt_count)
    W-->>P: email: update the card or pay on the hosted invoice page
    opt renewal needs 3DS
        S-->>W: v1.invoice.payment_action_required → email the hosted invoice link
    end
    alt Smart Retry or payer succeeds
        S-->>W: v1.invoice.paid → active, dunning cleared
    else retries exhausted
        S-->>W: v1.customer.subscription.updated (unpaid) or .deleted (canceled)
        W->>DB: unpaid or canceled + notification rows to the tuition_payment_alerts list and the parent
    end
```

### 11.3 Refund

```mermaid
sequenceDiagram
    autonumber
    participant ST as Staff
    participant S as Stripe (Dashboard + API)
    participant E as Event path
    participant W as worker
    participant DB as Postgres
    participant M as SES
    ST->>S: refund a charge in the Dashboard (full or partial)
    S->>E: v1.charge.refunded
    E->>W: FIFO group = account + charge id
    W->>S: retrieve the charge and list its refunds
    W->>DB: tx: upsert refund rows, attempt.amount_refunded, outbox effects
    alt full refund
        W->>DB: receipt void, book fee refunded
    else partial refund
        W->>DB: receipt void + replacement for the net amount
    end
    W->>M: payer email: refund confirmation
    S->>E: v1.refund.updated (pending → succeeded or failed)
    E->>W: refund state machine
    opt refund failed
        W->>M: staff alert, effects reversed
    end
```

### 11.4 Dispute

```mermaid
sequenceDiagram
    autonumber
    participant B as Card issuer
    participant S as Stripe
    participant E as Event path
    participant W as worker
    participant DB as Postgres
    participant ST as Staff (email + Dashboard)
    B->>S: chargeback or inquiry
    S->>E: v1.charge.dispute.created
    E->>W: event
    W->>S: retrieve dispute
    W->>DB: dispute needs_response, receipt on hold, staff alert notification (amount, evidence_due_by)
    W-->>ST: alert with a Dashboard link
    ST->>S: submit evidence in the Dashboard
    S->>E: v1.charge.dispute.updated → under_review
    S->>E: v1.charge.dispute.closed
    E->>W: event
    W->>S: retrieve dispute
    alt won
        W->>DB: won, release the receipt hold
    else lost
        W->>DB: lost, receipt void, book fee disputed_lost, note to staff
    end
```

### 11.5 Event processing

```mermaid
sequenceDiagram
    autonumber
    participant S as Stripe org destination (thin)
    participant A as api Lambda
    participant DB as Postgres
    participant Q as SQS stripe-events.fifo
    participant W as worker
    participant D as FIFO DLQ + alarm
    S->>A: POST /v1/stripe/events (thin notification, Stripe-Signature)
    A->>A: parse_event_notification with the signing secret
    alt bad signature
        A-->>S: 400
    else Postgres unreachable
        A-->>S: 503, Stripe retries for up to 3 days
    else unknown, pending or deactivated account, wrong mode or bad context
        A->>DB: insert stripe_event rejected_reason
        A-->>S: 200, metric, alarm
    else duplicate event id
        A-->>S: 200, nothing enqueued
    else new event
        A->>DB: insert stripe_event received
        A->>Q: send (group = account + object id, dedup = event id)
        A-->>S: 200
    end
    Q->>W: message, in order within its group
    W->>DB: BEGIN, lock stripe_event + local row (FOR UPDATE or advisory lock)
    W->>S: retrieve related object (Stripe-Context, Stripe-Version)
    W->>DB: forward-only apply + outbox rows + event processed, COMMIT
    alt retryable error
        W-->>Q: item failure, visibility backoff
        Q->>D: after 5 receives
    end
```

### 11.6 Reconciliation

```mermaid
sequenceDiagram
    autonumber
    participant SC as Scheduler 03:30 America/Halifax
    participant J as jobs
    participant DB as Postgres
    participant S as Stripe (Stripe-Context per account)
    participant Q as stripe-events.fifo
    participant O as SNS ops + staff email
    SC->>J: reconcile(run_date)
    J->>DB: active accounts
    loop each active account
        J->>S: GET /v1/account (health)
        J->>S: GET /v2/core/events since the watermark minus 48 h
        J->>DB: insert missing stripe_event rows (source reconcile)
        J->>Q: enqueue the missing events
        J->>S: list live subscriptions and the last 3 days of charges, refunds, disputes
        J->>DB: compare with the mirror
        J->>S: retrieve each local row not terminal after 1 h
        J->>DB: forward transitions (auto-fix) + reconciliation_finding rows
    end
    J->>DB: outbox: re-enqueue stuck pending rows, count dead rows
    J->>O: alerts: mismatches, backward differences, orphans, duplicates, dead rows
```

### 11.7 Account registration and deactivation

```mermaid
sequenceDiagram
    autonumber
    participant OA as Org admin
    participant SD as Stripe org Dashboard
    participant A as api
    participant DB as Postgres
    participant W as worker
    participant S as Stripe (Stripe-Context = school account)
    OA->>SD: add or create the account in the org, Dashboard checklist
    OA->>A: POST /v1/admin/stripe-accounts {acct_, pk_, purpose}
    A->>DB: tx: stripe_account pending + outbox account_verify
    A-->>OA: 202 operation
    W->>S: GET /v1/account (verification op allowed while pending)
    W->>DB: store the results: id, CA, cad, charges_enabled, key mode, verified_at or reason
    OA->>A: POST /v1/admin/stripe-accounts/ID/probe
    A->>S: create a SetupIntent (verification op)
    A-->>OA: client_secret + registered pk_
    OA->>S: Stripe.js with the registered pk_ retrieves it
    OA->>A: POST /v1/admin/stripe-accounts/ID/confirm-probe {retrieved}
    A->>S: cancel the SetupIntent
    alt worker checks and probe both passed
        A->>DB: active, pk_verified_at
    else a check fails
        A->>DB: stays pending, status_reason stored
    end
    Note over A,S: Nothing else to configure: the org destination already covers the account
    OA->>A: POST /v1/admin/stripe-accounts/ID/deactivate {acknowledge_open_subscriptions}
    A->>DB: count live subscriptions in the mirror
    alt open subscriptions and not acknowledged
        A-->>OA: 409 open_subscriptions + count
    else
        A->>DB: tx: deactivated, outbox rows paused, open attempts canceled, outbox pi_cancel
        A->>S: expire open Checkout Sessions (clean-up op)
        A-->>OA: 200 deactivated
        W->>S: cancel PaymentIntents in requires_action (clean-up op)
    end
```

### 11.8 Key rotation (no downtime)

```mermaid
sequenceDiagram
    autonumber
    participant OA as Org admin
    participant SD as Stripe org Dashboard
    participant SM as Secrets Manager
    participant L as api and worker Lambdas
    participant S as Stripe API
    OA->>SD: roll org-key-worker, old key expires in 24 h
    SD-->>OA: new sk_org_ value, shown once
    OA->>SM: PutSecretValue sabeel/prod/stripe/org-key-worker
    Note over L: secret cache TTL 5 min, a 401 forces one reload
    L->>SM: GetSecretValue when the cache expires
    L->>S: calls with the new key
    OA->>SD: after more than 5 min, check that the old key's request log shows 0 use
    OA->>SD: expire the old key now
    opt a Lambda still holds the old key
        S-->>L: 401
        L->>SM: reload, retry once with the new key
    end
    Note over OA,S: Signing secret: roll with up to 7 days of overlap, Stripe signs with both, then PutSecretValue
    Note over OA,S: Compromise: expire the old key immediately, same steps, then review the org security history and request logs
```

## 12. Data flow (PCI scope)

```mermaid
flowchart LR
    subgraph BR["Browser"]
        UI["Portal UI"]
        SJS["Stripe.js iframes<br/>embedded Checkout, Payment Element"]
    end
    subgraph AWS["Our systems (AWS)"]
        API["api Lambda<br/>org-key-api"]
        WK["worker and jobs Lambdas<br/>org-key-worker"]
        SM[("Secrets Manager<br/>2 org keys, 1 signing secret")]
        Q["SQS FIFO<br/>stripe-events, outbox"]
        PG[("Postgres<br/>stripe_account, stripe_customer, payment_attempt,<br/>stripe_subscription, refund, dispute,<br/>stripe_event, outbox, reconciliation_finding")]
    end
    subgraph ST["Stripe organization: donations, membership and school accounts"]
        OBJ["Customers, Checkout Sessions, SetupIntents,<br/>PaymentIntents, Subscriptions, Invoices,<br/>Refunds, Disputes, Products, Prices, Coupons"]
        DEST["Org event destination<br/>thin, organization members"]
    end
    UI -->|"subject id, bounded amount, Idempotency-Key"| API
    API -->|"client_secret + publishable_key (not stored)"| UI
    UI --> SJS
    SJS -->|"card number, CVC, 3DS: PCI data, never via AWS"| OBJ
    API -->|"Stripe-Context, Stripe-Version, Idempotency-Key,<br/>customer email, amounts, metadata.sabeel_ref"| OBJ
    OBJ -->|"ids, statuses, client_secret"| API
    WK -->|"off-session charges, subscriptions, catalogue, re-fetch"| OBJ
    OBJ -->|"ids, statuses, amounts, PM brand, last 4, expiry"| WK
    DEST -->|"thin notification: evt id, type, context, related object id"| API
    API -->|"notification, attempt rows"| PG
    API --> Q
    Q --> WK
    WK -->|"mirror, outbox, findings"| PG
    SM -.->|"org-key-api, signing secret"| API
    SM -.->|"org-key-worker"| WK
```

**Stored here:** Stripe IDs, statuses, amounts (minor units + currency), PM brand, last 4 digits and expiry, decline codes, `pk_` keys.
**Never stored here:** card number, CVC, `client_secret`, per-account secret or restricted keys.

Card entry happens only in Stripe iframes (embedded Checkout, Payment Element), so the scope stays SAQ A-like (NFR-20) [INFERRED from 03 §3 and the Stripe-hosted UI].

## 13. Failure matrix

"Alert?" names the ops alarm in 04 §2.4 (thresholds live there) or the payment alerts staff list (`tuition_payment_alerts` or `payment_alerts`, 04 §1.3). Each test ID (T-STR-nn) is a scenario in the CI org-sandbox suite, using the test cards [CONFIRMED, docs.stripe.com/testing], Stripe test clocks, `stripe trigger` and a fault-injecting transport.

| ID | Scenario | Detection | System behaviour | Final local state | User sees | Notification | Alert? | Test ID |
|---|---|---|---|---|---|---|---|---|
| F-01 | `card_declined`, on-session | Checkout UI; `payment_intent.payment_failed` | Stores `last_decline_code`; the session stays usable | attempt `open` (later `succeeded` or `canceled`) | Stripe's inline error; can try another card | – | N | T-STR-01 (4000 0000 0000 0002) |
| F-02 | `card_declined`, off-session (book fee, scheduled donation) | 402 `card_error` on create; the PaymentIntent ID is in the error | No automatic retry; pay-now link opens a new Checkout attempt | attempt `failed`; book fee `payment_failed`; schedule item `failed` | "Payment failed, pay now" | Payer email | N (metric) | T-STR-02 (4000 0000 0000 0341) |
| F-03 | `insufficient_funds` | `decline_code` | As F-02. Renewals: Smart Retries | As F-02 | As F-02 | Payer email | N | T-STR-03 (4000 0000 0000 9995) |
| F-04 | `expired_card` | 402 `expired_card`; a daily job flags saved cards that expire within 90 days | Asks for a new card (SetupIntent link). Renewals: hosted invoice page | attempt `failed`; PM flagged invalid | "Update your card" | Payer email | N | T-STR-04 (4000 0000 0000 0069) |
| F-05 | `incorrect_cvc` | On-session only, inline error | Nothing on the server | attempt `open` | Inline error | – | N | T-STR-05 (4000 0000 0000 0127) |
| F-06 | `authentication_required`, off-session | 402 on create; `payment_intent.requires_action`; `invoice.payment_action_required` | One-off: pay-now Checkout link; the old PaymentIntent is canceled when superseded, otherwise after 7 days. Invoice: hosted invoice URL. First tuition invoice: subscription `incomplete` for 23 h | attempt `requires_action` → `canceled` + new attempt; subscription `active` or `incomplete_expired` | "Confirm your payment" link | Payer email; school admin if `incomplete_expired` | N | T-STR-06 (4000 0027 6000 3184) |
| F-07 | `processing_error` | 402 `processing_error` | New attempt automatically after 1 h, at most 2; then as F-02 | `failed`, then a new attempt | Nothing unless the last one fails | Payer email on the final failure | N | T-STR-07 (4000 0000 0000 0119) |
| F-08 | 429 rate limit or `lock_timeout` | 429 + `Stripe-Rate-Limited-Reason`, or `lock_timeout` | SDK backoff (2 retries), then SQS visibility backoff, same key. `api` answers 503 `Retry-After` | Unchanged until success | "Try again" | – | Y (`stripe-api-errors`) | T-STR-08 (fault transport) |
| F-09 | Network timeout, unknown outcome | SDK timeout or connection error | Same key and frozen parameters for up to 23 h; then look up by `sabeel_ref`; link it or `gen+1` (§5) | `pending` → resolved | 503, then the same result on retry | – | Y (`stripe-api-errors`; unresolved rows → R-6) | T-STR-09 |
| F-10 | Stripe 5xx (response cached for the key) | 5xx | Treated as indeterminate: lookup after 5 min; not found → `gen+1` | `pending` → resolved | 503 | – | Y (`stripe-api-errors`) | T-STR-10 |
| F-11 | Stripe outage | Sustained 5xx or timeouts | Payment routes answer 503 "payments temporarily unavailable". Outbox backs off up to 1 h. Stripe redelivers events afterwards; run reconciliation on demand | attempts `pending` or `open` | Banner | – | Y, Sev1 (`stripe-api-errors`, `api-5xx-fast`) | T-STR-11 |
| F-12 | Our DB down while Stripe delivers events | Insert fails | Answer 503; Stripe retries for up to 3 days. Beyond that, R-1 gap-fill (30-day window) | Processed late | Delayed status | – | Y (`api-5xx-fast`, RDS event subscription) | T-STR-12 |
| F-13 | Duplicate events | PK conflict; FIFO dedup | 200, nothing enqueued; handler is a no-op on terminal rows | Unchanged | – | – | N (metric) | T-STR-13 (Dashboard resend) |
| F-14 | Out-of-order events | Expected | Re-fetch the latest state under the lock; forward-only; stale data ignored | Latest Stripe state | – | – | N (metric `stale_transition`) | T-STR-14 (shuffled delivery) |
| F-15 | Missing event, or destination disabled | R-1 finds unseen IDs; destination health check every 15 min | Enqueue what was missed; R-2 sync | Converges within 24 h; alarm within 15 min | Delayed status | – | Y (`stripe-destination-disabled`, `reconciliation-mismatch`) | T-STR-15 |
| F-16 | Double submit or concurrent requests | Client `Idempotency-Key`; the `uq_attempt_live_*` partial indexes (05); `FOR UPDATE` on the subject | The second call gets the same attempt and the open session's `client_secret` | One attempt | Same checkout | – | N | T-STR-16 (parallel POSTs) |
| F-17 | Partial refund | `charge.refunded` | Refund row; `amount_refunded`; receipt cancelled and replaced for the net amount, and an issued yearly combined receipt that lists it is voided and reissued from the live receipts (08 P2-34); book fee `partially_refunded` | refund `succeeded`; attempt stays `succeeded` | Refund in the history | Payer email | N | T-STR-17 |
| F-18 | Full refund | `charge.refunded` | Receipt void, and an issued yearly combined receipt that lists it is voided and reissued from the live receipts (08 P2-34); book fee `refunded`. Subscriptions are not changed (staff cancel separately) | refund `succeeded` | Refund in the history | Payer email | N | T-STR-18 |
| F-19 | Refund failed | `refund.updated` with status `failed` | Effects reversed (receipt reinstated) | refund `failed` | – | Staff | Staff email (`payment_alerts`) | T-STR-19 |
| F-20 | Dispute opened | `charge.dispute.created` | Dispute row; receipt on hold | `needs_response` or `warning_needs_response` | – | Staff, with the due date | Staff email (`payment_alerts`) | T-STR-20 (4061 2199 4639 3810; inquiry 4000 0000 0000 1976) |
| F-21 | Dispute won | `charge.dispute.closed` (won) | Hold released | `won` | – | Staff | N | T-STR-21 (`winning_evidence`) |
| F-22 | Dispute lost | `charge.dispute.closed` (lost) | Receipt void, and an issued yearly combined receipt that lists it is voided and reissued from the live receipts (08 P2-34); book fee `disputed_lost` (staff decide what is owed); totals net | `lost` | – | Staff | Staff email (`payment_alerts`) | T-STR-22 (`losing_evidence`) |
| F-23 | Subscription `past_due` | `invoice.payment_failed`; subscription updated | Email once per invoice attempt; membership kept during retries; tuition flagged | subscription `past_due` | "Payment failed, update your card" | Payer | N | T-STR-23 (test clock) |
| F-24 | Subscription `unpaid` | Subscription updated | Tuition (the schools account marks unpaid, 08 P2-32): parent and school admin notified, enrolment unchanged until an admin drops the child or payment is arranged. Membership: not expected, since the programs account cancels (08 P2-33); if seen, the membership ends | `unpaid` | "Membership suspended" or "Tuition overdue" | Payer + school admin | N | T-STR-24 |
| F-25 | Subscription `canceled` (retries, Dashboard or an approved request) | `customer.subscription.deleted` | Membership ends at `ended_at`; cancellation request closed; school admin notified | `canceled` | Canceled | Payer (+ admin) | N | T-STR-25 |
| F-26 | Currency or amount mismatch | `apply` compares with the frozen parameters; R-5 | Stripe's outcome is recorded; effects are held | attempt `succeeded` + `needs_review` | "Received, under review" | Finance staff | Staff email (`payment_alerts`) | T-STR-26 |
| F-27 | API version mismatch | CI gate; the response `Stripe-Version` differs from the pin (metric); 400 for an unknown version | Deploy blocked; at runtime the outbox row goes `dead` | Unchanged | 503 | – | Y (`outbox-dead`; CI blocks the deploy) | T-STR-27 |
| F-28 | Event from an unknown or ignored account | Not found in the registry | 200, `rejected_unknown_account`. If the account is on the ignore list (08 P2-5): 200, metric `ignored_account`, no row, no alarm | Only the event row (none if ignored) | – | – | Y (`stripe-event-unknown-account`), not for ignored accounts | T-STR-28 |
| F-29 | Event from a pending or deactivated account | Registry status | 200, `rejected_pending` or `rejected_deactivated`; no state change | Only the event row | – | – | Dashboard (`stripe-event-inactive-account`); staff email if a payment completes on a deactivated account | T-STR-29 |
| F-30 | Request without `Stripe-Context` | The adapter refuses before sending; CI recording transport | Not retried; outbox row `dead` | Unchanged | 503 | – | Y (`outbox-dead`) | T-STR-30 |
| F-31 | Account mismatch | FK or parent-link violation; `cross_account` (E-4); RBAC | Write rejected; event `ignored` | Unchanged | 403 or 409 | – | Y, Sev1 (`stripe-cross-account`) | T-STR-31 (account-isolation suite) |
| F-32 | Account removed from the org | 403 or 404 under that context [UNKNOWN shape, OQ-S6]; health check | After 3 failures the account goes `pending` (`unreachable`); its outbox rows are `paused`; checkouts on that account get 409 | account `pending` | "Payments unavailable" | Org admin | Y (`reconciliation-mismatch`, kind `account_health`) | T-STR-32 (sandbox: remove the account) |
| F-33 | Org key revoked, or the old key expired too early | 401 | Reload the secret once. Still 401 → payment routes 503, outbox `paused`. Events are still received, because the signing secret is separate | Unchanged | 503 | – | Y, Sev1 (`stripe-api-errors`, `outbox-dead`) | T-STR-33 |
| F-34 | Permission denied | 403 | Not retried; outbox `dead`. Not cached by Stripe, so the same key can be used after the fix (within 24 h) | Unchanged | 503 | – | Y (`stripe-permission-error`) | T-STR-34 |
| F-35 | 400 `idempotency_error` | 400 | No retry and no new key; row `dead`; fix the bug, then reconcile by hand | `pending` | 503 or delayed | – | Y (`outbox-dead`) | T-STR-35 |
| F-36 | 409, key still in use | 409 | Wait, then retry with the same key | Unchanged | – | – | N | T-STR-36 |
| F-37 | Invalid signature | `parse_event_notification` fails | 400 | None | – | – | Y (`stripe-bad-signature`) | T-STR-37 |
| F-38 | Two successful payments for one subject (what is left of STR-22) | Handler or R-4 finds a second `succeeded` attempt for the subject | Second attempt set to `needs_review`; staff refund it in the Dashboard | Both `succeeded`, one `needs_review` | – | Finance staff | Staff email (`payment_alerts`) | T-STR-38 |
| F-39 | Checkout abandoned | `checkout.session.expired` | attempt `canceled` | `canceled` | – | – | N | T-STR-39 |

## 14. STR issue resolution

Every STR issue is resolved. STR-21 and STR-22 keep a manual refund step in the Dashboard (ADR-06 grants no refund write). STR-22 also leaves a small race, which is detected and alerted (F-38).

| STR | Sev | Resolution | Where |
|---|---|---|---|
| STR-1 | Critical | No per-account secret anywhere. Org keys sit in Secrets Manager behind resource policies; `/v1/payment-account*` is dropped; every legacy key is rolled | §3.5, ADR-06, ADR-14 |
| STR-2 | Critical | Thin events + re-fetch; one handler per enabled type; handler errors never reach Stripe | §6, §10 |
| STR-3 | High | One org destination; always 200 after verification; health alarm every 15 min; gap-fill | §6, §9 |
| STR-4 | High | `enabled_events` is exactly the handled set, the same for every account | §10 |
| STR-5 | High | One pinned version on every call; unversioned thin events | §2 |
| STR-6 | High | `stripe_event` dedup on the PK; outbox `dedupe_key` for receipts and totals | §6, §8 |
| STR-7 | High | Ingestion only verifies, persists and enqueues; the work runs in the worker | §6 |
| STR-8 | Critical | Local row first; the worker calls Stripe through the outbox after commit, with a key | §5 |
| STR-9 | High | Deferred tuition is a `scheduled` row → outbox `sub_create` with a deterministic key; `uq_live_subscription` | §5, U-8 |
| STR-10 | High | One attempt per schedule item, with its own key, status guard and DLQ | §5, §8 |
| STR-11 | High | Account, product, price and amount bounds all come from the server | §1, §3.3 |
| STR-12 | High | The customer comes from the JWT via the `stripe_customer` mapping; the portal and card lists show only the caller's own | U-11, E-5 |
| STR-13 | Medium | The adapter checks the mode; each environment has its own sandbox org key; there is no fallback | §3.1 |
| STR-14 | Medium | The route is dropped (Q-15); saving a card for a scheduled donation is U-3 | §1 |
| STR-15 | Medium | Fulfilment gated on `payment_status`, plus the async Checkout events | §10 |
| STR-16 | Medium | Emails on `invoice.payment_failed` and `payment_action_required`; book fee gets a failure state and a pay-now link | §10, F-02 |
| STR-17 | Medium | `requires_action` states; `off_session` flags; recovery through the hosted invoice page or Checkout | §4, F-06 |
| STR-18 | Medium | Re-fetch, forward-only transitions, row lock | §4, §6 |
| STR-19 | Medium | A handler transaction commits all or nothing; membership subscriptions are mirrored like any other | §6 |
| STR-20 | Medium | Cancellations go through the outbox; effects are limited to the subscription's own subject and account | U-12, §8 |
| STR-21 | Medium | Refund and dispute events are mirrored with their effects. Creating refunds stays manual (ADR-06; 12 refunds in 30 days; Q-5) | §10, §11.3, §11.4 |
| STR-22 | Medium | One live attempt per book fee; a double success is detected and staff refund it (residual race) | F-16, F-38 |
| STR-23 | Low | One pinned SDK; `StripeClient` only | §2 |
| STR-24 | Low | No `payment_method_types`; a Payment Method Configuration per account | D-11 |
| STR-25 | Low | A `currency` column with a `cad` allowlist; no defaults | §1, 05 DBML |
| STR-26 | Low | One signing secret in Secrets Manager, rolled with overlap | §3.5 |
| STR-27 | Low | No `log_event`; no PII in metadata; redaction (ADR-02) | §1 |
| STR-28 | Low | The SDK parses the signature header case-insensitively | §6 |
| STR-29 | Low | `/v1/stripe/events` on the custom domain, with no stage name | ADR-13 |
| STR-30 | Low | `stripe_customer` unique per (account, user), plus a deterministic key | §1, §5 |
| STR-31 | Low | Catalogue writes go through the outbox; the old Price is archived | U-10 |
| STR-32 | Low | GiveWP objects are ignored, it keeps its own keys, and events arrive on a separate destination, so the two systems no longer interfere (Q-2) | §6 |
| STR-33 | Low | Matching uses stored IDs and the account's purpose, not `metadata.product_type` | §6 |

Other issues closed here: ARC-1, ARC-7, ARC-17, API-6, API-8, API-10, API-11, DM-2, DM-3, DM-5, DM-6, DM-11 (Stripe side), DM-13, DM-14, MON-3, NFR-23.

## Alternatives rejected

- **PaymentIntents + Payment Element for on-session payments:** we would own more UI and state; stripe-best-practices prefers Checkout.
- **SQS Standard for events:** no per-object serialisation, so more lock waits and more Stripe `lock_timeout`s. FIFO costs the same at about 1k events a month.
- **Processing events inside the webhook request:** a slow reply risks the shared destination being disabled (STR-7, 00 R-6).
- **The worker creating Checkout Sessions through the outbox:** the worker key would need Checkout write access, and the payer is present anyway.
- **A local ledger table:** it would duplicate Stripe's balance transactions, and no FR needs accounting.
- **Refunds started by the app, or automatic refund of duplicates:** ADR-06 grants no refund write, and 12 refunds in 30 days are manageable by hand.
- **Stripe-sent dunning emails:** a per-account Dashboard setting that every account would need, and emails would then come from two channels.
- **Subscription Schedules for deferred tuition:** they need an extra permission, and the outbox + `jobs` path is already idempotent.
- **Enforcing an IP allowlist of Stripe's addresses on the events route:** a stale list could reject real events and disable the org-wide destination. It is a metric only.
- **Pushing updates over WebSockets:** no FR needs real time; polling for up to 30 s is enough.

## Risks

| # | Risk | Mitigation |
|---|---|---|
| R-S1 | Org keys, org destinations and v1 thin events are recent (00 R-9) | Prove T-STR-01 to T-STR-39 in the staging org sandbox before cutover; ADR-13 fallback |
| R-S2 | A low-volume account has the 10,000 reads a month minimum | Reconciliation uses about 10–50 reads per account per day; metric per account |
| R-S3 | An email can be sent twice (crash between SES and the commit) | The copy is identical; the window is milliseconds |
| R-S4 | A FIFO poison message blocks its object's group until the DLQ, about 15 min | Only that one object is blocked; DLQ alarm; manual redrive |
| R-S5 | Row locks are held during a Stripe GET | `lock_timeout` 5 s; FIFO already serialises per object |
| R-S6 | Legacy WordPress-form subscriptions are matched by email at cutover and may match the wrong user | Each match is confirmed by an admin; unmatched ones become findings. After cutover only app-created subscriptions grant membership (08 P2-2) |
| R-S7 | Dynamic payment methods may enable pre-authorized debit for tuition, which settles over days | The configuration allows cards and wallets only (08 P2-31); the `processing` state stays handled |
| R-S8 | The failed-payment setting differs per account (schools: unpaid; donations and programs: cancel; 08 P2-32, P2-33) | Handlers support `unpaid`, `canceled` and staying `past_due`; the Dashboard checklist sets and records it |
| R-S9 | No GST/HST is collected (08 P2-35); the answer was given without an accountant's confirmation | If the fees turn out to be taxable: GST/HST registration number, a tax code per product and `automatic_tax` on Checkout and subscriptions |

## Open Questions

| # | Question | Why it matters |
|---|---|---|
| OQ-S1 | (Resolved 2026-12-05, 08 P2-31: card, Apple Pay, Google Pay and Link on all three accounts; no bank debit.) Which payment methods are allowed per account? Is tuition cards-only, as today? | Content of the Payment Method Configuration (D-11, R-S7) |
| OQ-S2 | (Resolved 2026-12-05: schools "mark unpaid", 08 P2-32; donations and programs "cancel", 08 P2-33.) What is each account's "after all retries fail" setting (cancel, mark unpaid, or leave past_due)? [UNKNOWN; the owner said "defaults"] | Final subscription state in F-24 and F-25 |
| OQ-S3 | (Resolved 2026-12-05, 08 P2-32: an admin decides; the enrolment is not dropped automatically.) What happens to an enrolment whose tuition becomes `unpaid` or `canceled` for non-payment: drop it automatically, or leave it to an admin? | F-24 currently only notifies |
| OQ-S4 | (Resolved 2026-12-05, 08 P2-34: void and reissue, as designed; a yearly combined receipt that lists the payment is voided and reissued too.) What do CRA rules require for receipts on refunds and lost disputes: void and reissue for the net amount? | Outbox effects in F-17, F-18 and F-22 |
| OQ-S5 | (Resolved 2026-12-05, 08 P2-35: no tax, as today; Stripe Tax stays off.) Are membership fees or book fees subject to GST/HST? | Stripe Tax is off (D-13) |
| OQ-S6 | (Verification item, not an owner question: CI org sandbox.) Which error does an org key return for an account outside the org, or for a request without `Stripe-Context`? Not documented | Exact handling in F-30 and F-32; to be established in the CI sandbox |
| OQ-S7 | (Verification item, not an owner question: CI org sandbox, 403-driven suite.) Does inline `price_data` on Checkout need Prices write on the `api` key? | Permission matrix (§3.2); the 403-driven suite will answer it |
| OQ-S8 | (Verification item, not an owner question: Stripe sandbox.) Do the Stripe pages the emails link to (hosted invoice page, billing portal, Checkout) offer Arabic (08 P2-37)? The Checkout font table in Stripe's docs names no `ar` locale [INFERRED] | An Arabic email may lead to an English payment page (04 R-O10); to be checked in the sandbox |
| Carried | 00 OQ-5 resolved 2026-12-04: org keys and `Stripe-Context` are acceptable (08 P2-1 [OWNER-CONFIRMED]). Still carried: 00 OQ-6 (access policies on org keys), OQ-8 decided 2026-12-05 (08 P2-4: GiveWP stays outside the app; the website team checks its Stripe connection before the first rehearsal; a pasted key gets a new restricted key at cutover), conflict C-1 resolved 2026-12-04 (08 P2-2: app only, WordPress form retired) | Blocking or cutover inputs |

## Requests to other docs

Status after the 2026-11-15 review ([10-review-log.md](10-review-log.md)).

| To | Request | Status |
|---|---|---|
| 00-decisions | ADR-06 (a): add worker **R Radar early fraud warnings** (§3.2). ADR-06 (c): `stripe_for` accepts a `pending` ref only for the two verification operations (§3.1). ADR-06 (e): the "livemode" check means the key's mode plus the `pk_` prefix (§3.4). ADR-07 (b): an automatic `active → pending` transition (`unreachable`, §4). ADR-13: final `enabled_events` = the 22 types in §10; the worker fetches only the related object (the full event only for gap-fill). ADR-04: two SQS FIFO queues with FIFO DLQs (`stripe-events`, `outbox`) and a `jobs` sweeper every 5 min | All accepted in 00 CR-2 (plus `deactivated` refs for clean-up ops) |
| API | `POST /v1/payments` (kinds U-1, U-2, U-4, U-7) and `GET /v1/payments/{id}`; `POST /v1/payment-methods/setup` (U-3, U-5); `POST /v1/billing-portal`; `/v1/admin/stripe-accounts` with `verify`, `probe`, `deactivate` (preview + confirm) and `reconcile`. Every POST requires `Idempotency-Key`. Responses with a `client_secret` also carry `publishable_key`. No request carries an account | Resolved with 02's names (canonical in 00): `POST /v1/checkout-sessions` (U-1, U-2, U-4), `POST /v1/book-fees/{id}/checkout-sessions` (U-7), `GET /v1/checkout-sessions/{id}` (poll), `POST /v1/setup-intents` (U-3), `POST /v1/student-applications/{id}/setup-intents` (U-5), `POST /v1/billing-portal-sessions`; `probe`, `confirm-probe`, `reconcile` added; `deactivate` is one synchronous call with `acknowledge_open_subscriptions`. This doc now uses those names |
| Notifications | Templates: payment failed, action required (with the hosted invoice or pay-now link), card expiring, refund confirmation, membership suspended or ended, tuition overdue; staff alerts for disputes, early fraud warnings, refund failures and `needs_review` | Done in 04 §1.3 rows 13–24, with the `payment_alerts` staff list |
| Ops/Monitoring | The alarms in §13 (Alert = Y), DLQ depth for both FIFO queues, `stale_transition` and `rejected_*` metrics, Stripe calls per key × account × operation | Done in 04 §2.3 – §2.4 (`stripe-api-errors`, `outbox-dead`, `stripe-cross-account` added); per account × operation as a Logs Insights query (00 ADR-06 f) |
| Testing | T-STR-01 to T-STR-39 against the CI org sandbox with the three app accounts; a recording transport for headers; test clocks for dunning | Done in 07 §4.3 |
| Migration | §3.5 steps inside the ADR-12 runbook; the post-ETL secret-pattern scan; rebuild the mirrors from Stripe (R-3, R-4) instead of copying the legacy tables | Open: no Migration doc yet; carried in the 10-review-log hand-off register |
| Data model (05) | The DBML fragment that was here. Drop `ddb.payment_accounts`, `ddb.customer_stripe_accounts`, `ddb.subscriptions`, RDS `subscription` and `pending_subscription` (replaced by `stripe_subscription`), and the Stripe columns on `book_fee` (moved to `payment_attempt`) | Done in 05. **[05-data-model.dbml](05-data-model.dbml) is the only schema.** The fragment was removed on 2026-11-15; 05 adopted it with these changes: typed subject FKs + `num_nonnulls` instead of `subject_type`/`subject_id`, so `uq_live_attempt` became `uq_attempt_live_book_fee`, `uq_attempt_live_schedule_item` and `uq_attempt_live_product` (05 D-10); `stripe_subscription.kind` and discount columns; `outbox.kind` limited to `stripe_call` and `domain`; `stripe_account.pk_verified_at` |

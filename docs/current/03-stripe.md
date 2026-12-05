# 03 — Stripe Integration (As-Is)

**Scope:** `[prod]` environment from `samconfig.toml` (stack `Membership-Module-Prod-Env`, `us-east-1`, `UseTestMode=false`).
The `CLAUDE.md` env placeholder was not filled in; the user confirmed `[prod]` on 2026-11-11 (see 04). It also fits the evidence: every Sabeel webhook endpoint in all three Stripe accounts targets API `uvk15slksj`, which is tagged `aws:cloudformation:stack-name=Membership-Module-Prod-Env` (`apigateway:GetRestApis`), and the provided keys are live-mode (`livemode:true` on all objects read).

**Method.** All calls were read-only:
- AWS: `cloudformation:DescribeStacks/ListStackResources`, `lambda:GetFunctionConfiguration/GetFunctionEventInvokeConfig`, `apigateway:GetRestApis/GetResources/GetMethod/GetStages`, `events:ListRules`, `dynamodb:DescribeTable`.
- Stripe MCP (`stripe-donations`, `stripe-programs`, `stripe-schools`): `get_stripe_account_info`, `GetWebhookEndpoints`, `GetEvents`.
- Stripe CLI 1.50.1 with `--api-key "$STRIPE_KEY_<ACCOUNT>"`: `events list`, `products list`, `prices list`, `coupons list`, `subscriptions list`, `payment_intents list`, each with `--limit 100`. Only aggregates are recorded here.
- Event lists cover roughly the last 30 days (Stripe's event retention).

Tests and test tooling were ignored. No secrets, emails or customer data appear below.

Legend: **[CONFIRMED]** seen directly · **[INFERRED]** deduced (source given) · **[OWNER-CONFIRMED]** owner answer in [08-answers.md](08-answers.md) · **[UNKNOWN]** → Open Questions.

---

## 1. Accounts

**Model: three independent Stripe accounts. Stripe Connect is not used.** [CONFIRMED] There are no `stripe_account=` or `Stripe-Account` usages in any non-test code (grep over all Stripe call sites). Each account has its own key.

**Key selection** (same pattern in every Lambda) [CONFIRMED]:
1. The caller picks an `account_name`: from the request body or query (`checkout/app.py:112`, `:187`), a URL path segment (`webhook/app.py:248`), a stored row (`subscription/app.py:345`, `product/app.py:639`), or a hard-coded constant `"schools"` (`school_system/stripe_service/app.py:26`, `book_fee_checkout/app.py:17`, `stripe_webhook/app.py:24`).
2. `GetItem` on DynamoDB `prod-payment-accounts` (PK `account_name`, ~3 items per `DescribeTable`).
3. KMS-decrypt `secret_live_key`, or `secret_test_key` when `USE_TEST_MODE=true` (e.g. `webhook/app.py:36-43`).
4. Assign to the module-global `stripe.api_key` (e.g. `checkout/app.py:112`).

The table stores these KMS-encrypted fields: `secret_live_key`, `public_live_key`, `secret_test_key`, `public_test_key`, `webhook_secret` (`payment_account/app.py:34-36`). Secrets Manager and env-var keys are not used.

| Account (`account_name`) | Stripe acct / display name | Purpose | Key source in code | Connect? | API version | Webhook endpoints | Events subscribed |
|---|---|---|---|---|---|---|---|
| `donations` | `acct_1SBaJqIShn7D26F2` "Donations" | One-time and recurring donations, any amount (Checkout, scheduled off-session charges) | `prod-payment-accounts["donations"]` (KMS). Chosen by client body/query (`checkout/app.py:112`), schedule row (`donation_scheduler/app.py:162`), URL path (`webhook/app.py:248`) | No | Account default **2025-08-27.basil** [INFERRED: all 100 recent events carry this `api_version`]. Endpoint: 2025-08-27.basil [CONFIRMED] | 1. `we_1U63Js…` → `https://uvk15slksj…/dev/v1/webhook/donations`, **enabled** [CONFIRMED]. 2. `we_1TaPlE…` → `https://sabeelcenter.ca?give-listener=stripe` (external GiveWP site, not this codebase), **enabled** [CONFIRMED] | (1) `checkout.session.completed`, `invoice.payment_succeeded`, `customer.subscription.created`, `customer.subscription.updated`. (2) `payment_intent.created/canceled/payment_failed/succeeded`, `customer.subscription.created/deleted` |
| `programs` | `acct_1SaRYpEkXvh5LHPm` "Programs" | Membership product (single recurring product) | `prod-payment-accounts["programs"]` [INFERRED from endpoint URL path]. Chosen as for donations; also `membership/app.py:222` | No | Account default **2025-11-17.clover** [INFERRED: events]. Endpoint: 2025-11-17.clover [CONFIRMED] | `we_1SsW1X…` → `https://uvk15slksj…/dev/v1/webhook/programs`: `disabled` on 2026-11-11, **enabled** on 2026-11-12 [CONFIRMED, `stripe webhook_endpoints list`]. Stripe disabled it automatically after constant event failures; the owner re-enabled it [OWNER-CONFIRMED, 08 Q-1] | `customer.subscription.created`, `customer.subscription.updated` |
| `schools` | `acct_1NIzkfEokohsS1k5` "Schools" | School tuition subscriptions (monthly), one-time book fees | `prod-payment-accounts["schools"]`, hard-coded (`stripe_service/app.py:26`, `book_fee_checkout/app.py:17`, `stripe_webhook/app.py:24`) | No | Account default **2022-11-15** [INFERRED: events]. Endpoint: **2022-11-15** [CONFIRMED] | 1. `we_1U62mM…` → `https://uvk15slksj…/dev/v1/webhook/school`, **enabled**. 2. Four legacy `bubbleapps.io` endpoints, all **disabled** [CONFIRMED] | (1) `payment_intent.succeeded`, `payment_intent.payment_failed`, `customer.subscription.created`, `customer.subscription.updated`, `checkout.session.completed` |

### 1.1 Catalogue structure (counts only) [CONFIRMED, Stripe CLI `--limit 100`, `has_more=false`]

| Account | Products (active / with default price) | Prices: one-time / recurring (intervals) | Currency | Coupons | Subscriptions (last 100) |
|---|---|---|---|---|---|
| donations | 17 (16 / 13) | 21 / 8 (month 6, week 1, day 1) | cad only | 1 | 45 total: active 13, canceled 31, incomplete_expired 1 |
| programs | 17 (16 / 14) | 18 / 9 (month 7, year 2) | cad only | 5 | 100+: active 20, canceled 74, incomplete_expired 5, past_due 1 |
| schools | 15 (15 / 10) | 19 / 18 (month 18) | cad only | 11 (7 match the code's `discount-<n>-percent-off` pattern, `stripe_service/app.py:77-78`) | 100+: active 91, incomplete_expired 8, past_due 1. All 100 carry `metadata.enrollment_id` |

**Totals by status (re-checked 2026-11-12, `stripe subscriptions list --status <s>` paged to `has_more=false`)** [CONFIRMED]: active: donations 13, programs 71, schools 229; past_due: donations 0, programs 1, schools 3. The "last 100" column above is a sample of the most recent subscriptions, not a total.

**Which system sells what** (see also §1.4):

| Flow | Owner answer | Evidence | Status |
|---|---|---|---|
| Membership (programs) | Sold through this app (Checkout on `stripe-programs` + webhook) [OWNER-CONFIRMED, 08 Q-1] | 0 `checkout.session.completed` events on programs in ≈30 days (re-checked 2026-11-12, `stripe events list --type checkout.session.completed`); the programs endpoint is not subscribed to that event; the newest 100 subscriptions carry WordPress-form metadata (`wpsf_*`) [CONFIRMED, 08 Q-1 evidence] | **Conflict C-1** (08) |
| Donations via GiveWP | Separate WordPress system, out of rebuild scope [OWNER-CONFIRMED, 08 Q-2] | Of the newest 100 donation PaymentIntents, 42 carry GiveWP-style and 7 `wpsf_*` metadata; 2 Checkout sessions in 30 days came from this app [CONFIRMED/INFERRED, 08 R-8] | Consistent |
| CRA receipts for GiveWP donations | GiveWP issues them; the app's `TaxReceipt` covers only app-created donations [OWNER-CONFIRMED, 08 Q-3] | `TaxReceipt` 2 invocations in 30 days (07) | Consistent |

- No product in any account has `metadata.product_type`. The code stamps `product_type=membership` on the membership product (`membership/app.py:225-228`), so the live membership product was not created by the current code path [INFERRED].
- No price uses `custom_unit_amount`. "Any amount" donations are created as ad-hoc inline `price_data` per session (`checkout/app.py:120-127`).

### 1.2 Recent delivery failures (`pending_webhooks > 0`) [CONFIRMED, Stripe CLI/MCP]

| Account | Event type | Count with pending_webhooks>0 / total (≈30 days) | Oldest pending |
|---|---|---|---|
| donations | `customer.subscription.updated` | **15 / 15** | 2026-10-13 |
| programs | `customer.subscription.updated` | **7 / 13** | 2026-10-23 |
| schools | `customer.subscription.updated` | 2 found via MCP `delivery_success=false` (2026-10-23, 2026-10-29); 0 in the latest 100 (since 2026-11-01); no longer pending on 2026-11-12, cause not determined (needs log content) [CONFIRMED, 08 R-11] | 2026-10-23 |
| all | `invoice.payment_failed`, `customer.subscription.deleted`, `checkout.session.completed`, `payment_intent.requires_action`, `charge.refunded` | 0 pending | – |

Other 30-day counts: `invoice.payment_failed` 11 / 3 / 14 · `customer.subscription.deleted` 28 / 1 / 4 · `payment_intent.requires_action` 4 / 2 / 0 · `charge.refunded` 0 / 3 / 9 · `charge.dispute.created` 0 / 0 / 0 (donations / programs / schools).

### 1.3 SDK vs API versions

| Where | Version | Evidence |
|---|---|---|
| `stripe==10.12.0` pinned (subscription, donation_scheduler, scheduled_donation, membership, webhook, user, school stripe_service, book_fee_checkout, stripe_webhook) | Sends `Stripe-Version: 2024-06-20` | [CONFIRMED] `*/requirements.txt:1-2`; `stripe/_api_version.py` in the PyPI wheel for 10.12.0 (downloaded, not executed) |
| `stripe` unpinned (`product/`, `checkout/`) | Latest at build time; prod last built 2026-11-10 | [CONFIRMED] `product/requirements.txt:1`, `checkout/requirements.txt:1`; actual version deployed not read. `ui_mode="embedded_page"` works in prod: app-created sessions completed with `ui_mode` `embedded` [CONFIRMED, 08 R-10] |
| `pyproject.toml` | `stripe>=10.12.0` | `pyproject.toml:21` |
| No code sets `stripe.api_version` | Each SDK's built-in pin applies | grep (no matches) |
| Webhook payload versions | basil / clover / 2022-11-15 (per endpoint, §1) | [CONFIRMED] |
| Latest Stripe API | `2026-10-28.endive` per the bundled `upgrade-stripe` skill snapshot (2026-11-11); `2026-09-30.endive` per the `stripe-best-practices` skill; latest Python SDK 16.0.0 | Not verified against docs.stripe.com |

As a result, one deployment talks to Stripe with at least **two SDK majors** and receives webhooks in **three payload versions**. None of them matches the 2024-06-20 version used for API calls.

### 1.4 Account settings (Billing, risk, keys)

| Setting | Value | Label / evidence |
|---|---|---|
| Smart Retries / dunning | Stripe defaults (Smart Retries on) | [OWNER-CONFIRMED, 08 Q-5] (not exposed by the API) |
| Stripe-sent customer emails (receipts, failed payments) | None | [OWNER-CONFIRMED, 08 Q-5] |
| Radar / 3DS | No customisation | [OWNER-CONFIRMED, 08 Q-5] |
| Disputes | Handled manually in the Stripe Dashboard; disputes ever: donations 0, programs 0, schools 1 | [OWNER-CONFIRMED, 08 Q-5]; counts [CONFIRMED, `stripe disputes list`] |
| Billing Portal | programs: active default configuration (payment-method update, invoice history, customer update on; cancel, update, pause off). donations, schools: no configuration | [CONFIRMED, `stripe billing_portal configurations list`, 08 R-19] |
| Key rotation | Live secret keys and webhook secrets **not rotated** since `GET /v1/payment-account*` became public | [OWNER-CONFIRMED, 08 Q-4] |
| `prod-payment-accounts` items | Exactly 3 (`donations`, `programs`, `schools`), each with live/test secret and public keys and a webhook secret | [CONFIRMED, DynamoDB counts only, 08 R-12] |

---

## 2. Flows (sequence diagrams)

### 2.1 One-time / recurring donation or membership via embedded Checkout

```mermaid
sequenceDiagram
    autonumber
    participant C as Client (portal)
    participant AG as API Gateway (prod, stage /dev)
    participant CO as CheckoutFunction
    participant D as DynamoDB
    participant S as Stripe (account chosen by client)
    participant WH as WebhookFunction
    participant TR as TaxReceiptFunction
    C->>AG: POST /v1/checkout/session {email, product{account_name,id,default_price_id,product_type,mode}, custom_price}
    Note over AG: Authorizer NONE ⚠ STR-11
    AG->>CO: invoke
    CO->>D: GetItem payment-accounts[account_name] + KMS decrypt
    Note over CO: account & price taken from client body ⚠ STR-11
    CO->>D: GetItem customer-stripe-accounts(email, account)
    alt no mapping
        CO->>S: Customer.create (no idempotency key) ⚠ STR-30
        CO->>D: PutItem mapping (unconditional)
    end
    CO->>S: checkout.Session.create(ui_mode=embedded_page, price or price_data, metadata)
    CO-->>C: client_secret
    C->>S: complete embedded Checkout
    S-->>C: redirect return_url?session_id=…
    C->>AG: GET /v1/checkout/session-status (Cognito)
    AG->>CO: Session.retrieve → {status}
    Note over C,CO: status only shown to the user, nothing stored locally
    S->>WH: checkout.session.completed (donations endpoint)
    Note over WH: no dedup, no payment_status check ⚠ STR-6 ⚠ STR-15
    WH->>D: Products.total_raised += amount, donor_count += 1
    WH->>TR: async invoke send_individual (new receipt UUID each time) ⚠ STR-6
    TR->>D: Put tax receipt + SES email
```

### 2.2 Saved card and scheduled donations (donations account)

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant AG as API Gateway
    participant CO as CheckoutFunction
    participant SD as ScheduledDonationFunction
    participant EB as EventBridge cron(0 1 * * ? *)
    participant DS as DonationSchedulerFunction
    participant D as DynamoDB
    participant S as Stripe (donations)
    participant TR as TaxReceiptFunction
    C->>AG: POST /v1/checkout/setup (Authorizer NONE)
    AG->>CO: invoke
    Note over CO: TypeError: 3 args to 2-arg helper → 500 ⚠ STR-14
    C->>AG: GET /v1/checkout/payment-methods?email=… (Cognito)
    AG->>CO: PaymentMethod.list(customer of ANY email) ⚠ STR-12
    C->>AG: POST /v1/donations/schedules {account_name, amount_cents, payment_method_id, dates}
    AG->>SD: invoke (caller email from JWT)
    SD->>S: PaymentMethod.retrieve (ownership check)
    SD->>D: Put DonationSchedules (status active, donations[] pending)
    EB->>DS: daily async invoke (no DLQ/destination, default 2 retries) ⚠ STR-10
    loop each active schedule with today's date pending
        DS->>S: PaymentIntent.create(off_session, confirm, cad) — no idempotency key ⚠ STR-10
        alt success
            DS->>D: donations[i].status=processed (write errors swallowed) ⚠ STR-10
            DS->>TR: async tax receipt
        else CardError incl. authentication_required ⚠ STR-17
            DS->>D: donations[i].status=failed
            DS->>C: SES failure email
        end
    end
```

### 2.3 Donation / membership subscription lifecycle (donations + programs accounts)

```mermaid
sequenceDiagram
    autonumber
    participant C as Member
    participant A as Admin
    participant AG as API Gateway
    participant SU as SubscriptionFunction
    participant CO as CheckoutFunction
    participant D as DynamoDB (Users, Subscriptions, CancellationRequests)
    participant S as Stripe
    participant WH as WebhookFunction
    Note over C,S: Creation = Checkout mode=subscription (flow 2.1)
    S->>WH: customer.subscription.created
    WH->>S: Customer.retrieve (email)
    alt membership product (local Products type-index)
        WH->>D: Users membership_type/start/end, sabeel_membership_id (full Users scan) ⚠ STR-7
        WH->>D: latest application → COMPLETE
        Note over WH: finally: return → errors swallowed, Subscriptions mirror skipped ⚠ STR-19
    else other product
        WH->>D: Put Subscriptions record
    end
    S->>WH: customer.subscription.updated (renewal, past_due, cancel…)
    Note over WH: AttributeError on items.data.get → HTTP 500 every time ⚠ STR-2
    Note over S,WH: programs endpoint auto-disabled by Stripe, re-enabled Nov 2026 ⚠ STR-3
    C->>AG: DELETE /v1/subscription {email, account_name} (email from body) ⚠ STR-12
    AG->>SU: Subscription.list → first active/past_due → Put CancellationRequest(pending)
    A->>AG: PUT /v1/subscription/cancellation approve
    AG->>SU: Subscription.cancel (immediate)
    SU->>D: request=approved, Users membership_type=none, status=canceled (any account) ⚠ STR-20
    C->>AG: DELETE /v1/subscriptions/{id} | PATCH amount | PUT resume
    AG->>SU: check local Subscriptions owner/status (stale) ⚠ STR-4
    SU->>S: cancel / Price.create + Subscription.modify / modify(cancel_at_period_end=false)
    SU->>D: update local record (failure only logged) ⚠ STR-20
    S--xWH: customer.subscription.deleted / invoice.paid / invoice.payment_failed — not subscribed on donations endpoint ⚠ STR-4 ⚠ STR-16
    C->>AG: POST /v1/checkout/portal {email, account_name} (email from body) ⚠ STR-12
    AG->>CO: billing_portal.Session.create → url (customer can cancel/change outside app)
```

### 2.4 Generic webhook processing (`POST /v1/webhook/{accountName}`)

```mermaid
sequenceDiagram
    autonumber
    participant S as Stripe
    participant AG as API Gateway (Authorizer NONE)
    participant WH as WebhookFunction (timeout 3 s)
    participant D as DynamoDB
    participant K as KMS
    S->>AG: POST /dev/v1/webhook/{donations|programs}
    AG->>WH: proxy event
    WH->>D: GetItem payment-accounts[accountName]
    WH->>K: decrypt secret key + webhook_secret
    Note over WH: 3 s timeout incl. KMS + Stripe calls ⚠ STR-7
    WH->>WH: Webhook.construct_event (header key "Stripe-Signature", case-sensitive) ⚠ STR-28
    alt invalid signature/payload
        WH-->>S: 400 (Stripe retries)
    end
    Note over WH: no event-id dedup, no ordering check ⚠ STR-6 ⚠ STR-18
    WH->>WH: dispatch on type (7 types, others → 200 no-op)
    alt handler raises
        WH-->>S: 500 → Stripe retries up to 3 days, may disable endpoint ⚠ STR-2
    else
        WH-->>S: 200
    end
```

### 2.5 School: payment method, approval, book fee charge, subscription

```mermaid
sequenceDiagram
    autonumber
    participant P as Parent
    participant A as Admin
    participant AG as API Gateway (Cognito)
    participant SA as StudentApplicationService (VPC)
    participant SS as StripeServiceFunction
    participant PG as Postgres (RDS)
    participant D as DynamoDB (customer map)
    participant S as Stripe (schools)
    participant SC as SubscriptionScanner cron(0 7 * * ? *)
    P->>AG: POST …/payment-method/setup-intent
    AG->>SA: owner check
    SA->>SS: invoke create_setup_intent
    SS->>D: get/create customer mapping (Customer.create, no idempotency key) ⚠ STR-30
    SS->>S: SetupIntent.create(usage=off_session, payment_method_types=[card])
    SA-->>P: client_secret → Stripe.js confirms card
    P->>AG: POST …/payment-method {payment_method_id}
    SA->>SS: validate_and_attach_payment_method (≥90 days validity, attach)
    SA->>PG: application.stripe_payment_method_id, validated=true
    A->>AG: POST /v1/student_applications/{id}/approve
    AG->>SA: open transaction, flush BookFee(PENDING)
    SA->>SS: charge_book_fee → PaymentIntent.create(off_session, confirm, metadata.book_fee_id), no idempotency key ⚠ STR-8
    Note over SA: charge failure is logged only, BookFee stays PENDING ⚠ STR-16
    alt program already started
        SA->>SS: create_subscription (Subscription.create, anchor day 1, coupon, metadata) ⚠ STR-8 ⚠ STR-17
    else not started
        SA->>PG: add PendingSubscription
    end
    SA->>PG: COMMIT (after Stripe calls) ⚠ STR-8
    SC->>PG: due PendingSubscriptions
    SC->>SS: create_subscription
    SC->>PG: delete pending + COMMIT (failure → duplicate next day) ⚠ STR-9
```

### 2.6 School: book fee Checkout and school webhook

```mermaid
sequenceDiagram
    autonumber
    participant P as Parent
    participant AG as API Gateway
    participant FS as FinancialService (VPC)
    participant BF as BookFeeCheckoutFunction
    participant PG as Postgres
    participant S as Stripe (schools)
    participant SW as StripeWebhookFunction (VPC, 29 s)
    P->>AG: POST /v1/book-fees/{id}/checkout (Cognito, owner check)
    FS->>PG: BookFee status must be PENDING
    FS->>BF: invoke {book_fee_id, email, amount}
    BF->>S: checkout.Session.create(mode=payment, cad, payment_method_types=[card], metadata.book_fee_id)
    FS->>PG: BookFee.stripe_checkout_session_id
    FS-->>P: checkout_url (hosted)
    Note over P,S: parent can pay while the off-session charge from 2.5 also succeeds ⚠ STR-22
    S->>AG: POST /dev/v1/webhook/school (Authorizer NONE)
    AG->>SW: invoke
    SW->>SW: construct_event (secret from payment-accounts["schools"])
    alt checkout.session.completed / payment_intent.succeeded
        SW->>PG: BookFee PENDING→PAID (guard: only if PENDING), unknown row → 500 retry
    else payment_intent.payment_failed
        SW->>PG: BookFee.last_payment_failure_reason (stays PENDING)
    else customer.subscription.created
        SW->>PG: insert Subscription if absent (dedup by stripe_sub_id), next_payment_date from items[0] (absent on 2022-11-15) ⚠ STR-5
    else customer.subscription.updated
        SW->>PG: overwrite status/discount (no ordering check) ⚠ STR-18, unknown → 500 retry
    else customer.subscription.deleted / invoice.* / charge.refunded
        Note over SW: not subscribed and not handled ⚠ STR-4 ⚠ STR-21
    end
```

### 2.7 Refunds and disputes

No code path creates or handles refunds or disputes (grep: no `Refund`, `charge.refunded` or `dispute` in non-test code) [CONFIRMED]. Disputes are handled manually in the Dashboard [OWNER-CONFIRMED, 08 Q-5]. Refunds happen in the Stripe Dashboard (programs: 3, schools: 9 `charge.refunded` in about 30 days) and never reach local state ⚠ STR-21.

```mermaid
sequenceDiagram
    participant Op as Staff (Stripe Dashboard)
    participant S as Stripe
    participant WH as Webhooks
    participant DB as Local DBs
    Op->>S: refund / respond to dispute
    S--xWH: charge.refunded, charge.dispute.* (not subscribed) ⚠ STR-21
    Note over DB: BookFee stays PAID, donation totals and tax receipts unchanged ⚠ STR-21
```

---

## 3. Data flow: what goes to Stripe, what comes back, where it is stored

```mermaid
flowchart LR
    subgraph Client
        UI[Portal / Stripe.js]
    end
    subgraph AWS
        PA[(DDB prod-payment-accounts<br/>KMS-encrypted sk/pk/whsec)]
        CM[(DDB prod-customer-stripe-accounts<br/>email+account → customer_id)]
        PR[(DDB Products<br/>id=Stripe product id, default_price_id, price_in_cents,<br/>total_raised, donor_count)]
        SUB[(DDB Subscriptions<br/>sub id, status, price, period, amount)]
        US[(DDB Users<br/>membership_type/status/dates)]
        DSCH[(DDB DonationSchedules<br/>payment_method_id, donations.status)]
        TRX[(DDB TaxReceipts<br/>payment_intent_id)]
        PG[(Postgres<br/>Program.stripe_price_id, Subscription.stripe_sub_id/status,<br/>BookFee.status/payment_intent/checkout_session,<br/>StudentApplication.stripe_payment_method_id,<br/>SchoolSystemSettings product ids)]
    end
    subgraph Stripe[3 Stripe accounts]
        SO[Customer, Product, Price, Coupon,<br/>Checkout Session, SetupIntent, PaymentMethod,<br/>PaymentIntent, Subscription, Billing Portal]
    end
    PA -->|decrypted key| SO
    UI -->|email, amount, account_name, product ids| SO
    SO -->|customer.id| CM
    SO -->|product.id, price.id| PR
    SO -->|product.id, price.id| PG
    SO -->|client_secret| UI
    SO -->|payment_method_id| PG
    SO -->|payment_method_id| DSCH
    SO -->|sub id/status via API or webhook| SUB
    SO -->|sub status, period end| US
    SO -->|sub/PI/session via webhook| PG
    SO -->|session amount, payment_intent via webhook| PR
    SO -->|payment_intent id| TRX
    UI -.->|metadata: user_email, account_name, product_id,<br/>enrollment_id, parent_id, discount_percent, book_fee_id| SO
```

Data sent to Stripe [CONFIRMED]: customer email plus metadata `user_email` and `account_name` (`checkout/app.py:79-82`), session metadata `user_email/account_name/product_id` (`checkout/app.py:156-160`), subscription metadata `enrollment_id/parent_id/discount_percent` (`stripe_service/app.py:223-227`), PaymentIntent metadata `book_fee_id` (`stripe_service/app.py:303`), Checkout metadata `book_fee_id/user_email` (`book_fee_checkout/app.py:111`). Amounts are always integer minor units (`models/price.py:52`, `scheduled_donation/app.py:85`). No card data touches the backend; Stripe.js and Elements are used [INFERRED from the SetupIntent and Checkout client_secret flows].

---

## 4. Touchpoints

`SA` = StudentApplicationService, `CE` = ClassroomEnrollmentService, `FS` = FinancialService, `SC` = SubscriptionScanner, all invoking `StripeServiceFunction` (`SS`) synchronously. "Idempotent?" means a Stripe idempotency key or deterministic ID is used. No `idempotency_key` appears anywhere in non-test code (grep) [CONFIRMED].

| Operation | Stripe object/API | Account | Trigger | Local writes (before → after) | Idempotent? | Evidence |
|---|---|---|---|---|---|---|
| Get/create customer | Customer.create | any | checkout session/setup, SS actions, book-fee checkout | before: GetItem map → after: PutItem map (unconditional) | No | `checkout/app.py:70-100`, `stripe_service/app.py:52-74`, `book_fee_checkout/app.py:43-65` |
| Create Checkout Session (embedded) | checkout.Session.create | client-chosen | `POST /v1/checkout/session` (NONE auth) | none | No | `checkout/app.py:150-161` |
| Session status | checkout.Session.retrieve | client-chosen | `GET /v1/checkout/session-status` | none | n/a | `checkout/app.py:187-200` |
| SetupIntent (donations) | SetupIntent.create (`payment_method_types=[card]`) | client-chosen | `POST /v1/checkout/setup` (NONE auth; broken, STR-14) | none | No | `checkout/app.py:216-230` |
| List cards | PaymentMethod.list | client-chosen | `GET /v1/checkout/payment-methods` | none | n/a | `checkout/app.py:260-273` |
| Billing portal | billing_portal.Session.create | client-chosen | `POST /v1/checkout/portal` | none | No | `checkout/app.py:304-307` |
| Verify card for schedule | PaymentMethod.retrieve | body `account_name` | `POST /v1/donations/schedules` | after: Put DonationSchedules | n/a | `scheduled_donation/app.py:104-134` |
| Scheduled donation charge | PaymentIntent.create (off_session, confirm, cad) | schedule row | EventBridge daily 01:00 UTC | after: donations[i].status, schedule completed, tax-receipt invoke | No | `donation_scheduler/app.py:186-211` |
| Request cancellation | Subscription.list | body | `DELETE /v1/subscription` | after: Put CancellationRequest | n/a | `subscription/app.py:117-152` |
| Approve cancellation | Subscription.cancel | request row | `PUT /v1/subscription/cancellation` | after: request approved, Users membership none/canceled | No | `subscription/app.py:240-258` |
| Self-cancel | Subscription.cancel | local record | `DELETE /v1/subscriptions/{id}` | before: read local; after: status canceled (errors logged) | No | `subscription/app.py:333-373` |
| Change amount | Subscription.retrieve, Price.create, Subscription.modify (proration none) | local record | `PATCH /v1/subscriptions/{id}` | after: amount, price_id | No (new Price every call) | `subscription/app.py:412-452` |
| Resume | Subscription.modify(cancel_at_period_end=false) | local record | `PUT /v1/subscriptions/{id}/resume` | after: cancel_at_period_end=false | No | `subscription/app.py:492-507` |
| Create product | Product.create(default_price_data) | body | `POST /v1/products/stripe` (admin) | after: Put Products, category count | No | `product/app.py:400-445` |
| Update product price | Price.create, Product.modify(default_price); Price.modify(active=false) on conflict | item | `PATCH /v1/products/{id}` (admin) | after: conditional Update (old price not archived) | No | `product/app.py:680-735` |
| Deactivate product | Product.retrieve, Product.modify(active=false) | item | `DELETE /v1/products/{id}` (admin) | after: status INACTIVE | n/a | `product/app.py:814-830` |
| Membership product | Product.create, Price.create, Product.modify | body | `PUT /v1/membership` (admin) | after: Put Products (conditional) | No | `membership/app.py:225-290` |
| Membership price change | Price.create, Price.modify(active=false), Product.modify | stored | `PATCH /v1/membership` (admin) | after: Update Products | No | `membership/app.py:356-415` |
| Archive membership | Product.modify(active=false) | stored | `DELETE /v1/membership` (admin) | after: Delete Products | n/a | `membership/app.py:450-470` |
| Webhook customer lookup | Customer.retrieve, Product.retrieve | path | Stripe webhook | see §5 | n/a | `webhook/app.py:130,321,465` |
| Lifetime school products | Product.create | schools | `POST /v1/admin/stripe/products` (CE) | before: settings check; after: SchoolSystemSettings | Partly (local check, no key) | `classroom_enrollment_service/app.py:733-770`, `stripe_service/app.py:100-109` |
| Program price | Price.create (cad, month) | schools | `POST /v1/admin/programs` (CE) | before: commit Program; after: Program.stripe_price_id | No | `classroom_enrollment_service/app.py:801-835`, `stripe_service/app.py:112-122` |
| School SetupIntent | SetupIntent.create (off_session, card) | schools | `POST …/payment-method/setup-intent` (SA) | none | No | `student_application_service/app.py:1341-1343`, `stripe_service/app.py:125-142` |
| Validate/attach card | PaymentMethod.retrieve/attach | schools | `POST …/payment-method` (SA) | after: application PM id, validated | n/a (attach guarded) | `stripe_service/app.py:145-184` |
| Coupon | Coupon.create(id=discount-N-percent-off) | schools | subscription create/discount update | none | **Yes** (deterministic ID) | `stripe_service/app.py:81-97` |
| Create tuition subscription | PaymentMethod.retrieve + attach if not on the customer (`stripe_service/app.py:210-212`), Subscription.create (anchor day 1, create_prorations, metadata) | schools | approve (SA), scanner (SC) | before: none (SA commits after); after (SC): delete PendingSubscription | No | `stripe_service/app.py:206-234`, `student_application_service/app.py:1896`, `subscription_scanner/app.py:179-207` |
| Update discount | Subscription.modify(discounts, metadata) | schools | sibling/fin-aid recompute (SA, FS, CE) | after: Subscription.status, discount | No | `stripe_service/app.py:251-270`, `financial_service/app.py:342-346,430-434` |
| Cancel tuition subscription | Subscription.cancel | schools | admin approve/cancel (FS), scanner (SC) | after: Subscription.status, enrollment DROPPED | No | `stripe_service/app.py:277`, `financial_service/app.py:1543-1546`, `subscription_scanner/app.py:86-101` |
| Book fee auto-charge | PaymentIntent.create (off_session, confirm, cad) | schools | approve (SA) | before: flush BookFee PENDING (uncommitted) | No | `stripe_service/app.py:281-305`, `student_application_service/app.py:1849-1866` |
| Book fee Checkout (hosted) | checkout.Session.create (`payment_method_types=[card]`) | schools | `POST /v1/book-fees/{id}/checkout` (FS→BF) | after: BookFee.stripe_checkout_session_id | No | `book_fee_checkout/app.py:95-112`, `financial_service/app.py:1196-1229` |
| Data migration script | Subscription.list | manual | `scripts/migrate_data.py` (key literal placeholder `""`) | n/a | n/a | `scripts/migrate_data.py:40,96` |

---

## 5. Webhook events

**Generic handler** (`webhook/app.py`). Signature verification: yes, `construct_event` (`:266`). Dedup: none. Ordering: none. Response codes: unhandled type → 200 (`:279-299`); handler exception → 500 (`:294-297`); invalid signature → 400.

**School handler** (`school_system/stripe_webhook/app.py`). Signature verification: yes (`:390`). Dedup: only `subscription.created` (row exists, `:129-132`) and the BookFee PENDING guard (`:230-233`, `:287-290`). Unhandled type → 200 (`:399-403`); `SQLAlchemyError` or row-not-found → 500 (`:405-415`); other exceptions are uncaught → Lambda error → 502 from API Gateway [INFERRED].

| Account | Event | Subscribed? | Handled? | Handler | Effect |
|---|---|---|---|---|---|
| donations, programs | `customer.subscription.created` | Yes / Yes (programs endpoint re-enabled, 08 Q-1) | Yes | `handle_subscription_created` `webhook/app.py:307` | Membership: Users type/dates/ID, application COMPLETE. Else: Put Subscriptions |
| donations, programs | `customer.subscription.updated` | Yes / Yes | **Crashes** | `handle_subscription_updated` `:448` | Intended: Users end date/status + Subscriptions upsert. Actual: AttributeError at `:456` → 500 (STR-2) |
| donations, programs | `customer.subscription.deleted` | **No** / **No** | Yes | `handle_subscription_deleted` `:524` | Subscriptions status=canceled (never fires) |
| donations, programs | `invoice.payment_failed` | No / No | No-op | `handle_payment_failed` `:553` | `pass` |
| donations, programs | `invoice.payment_succeeded` | Yes / No | No-op | `handle_payment_succeeded` `:558` | none (docstring only) |
| donations, programs | `invoice.paid` | No / No | Yes | `handle_invoice_paid` `:612` | Products total_raised/donor_count += (never fires) |
| donations, programs | `checkout.session.completed` | Yes / No | Yes (mode=payment only) | `handle_checkout_completed` `:565` | Products stats += amount_total; async tax receipt |
| donations, programs | `checkout.session.async_payment_succeeded/failed` | No | No | – | – |
| donations, programs | `charge.refunded`, `charge.dispute.*` | No | No | – | – |
| schools | `customer.subscription.created` | Yes | Yes | `_handle_subscription_created` `:95` | Insert Subscription (status, next_payment_date, discount) if absent |
| schools | `customer.subscription.updated` | Yes | Yes | `_handle_subscription_updated` `:155` | Overwrite status/next_payment_date/discount; unknown sub → 500 |
| schools | `checkout.session.completed` | Yes | Yes (mode=payment + book_fee_id) | `_handle_checkout_session_completed` `:192` | BookFee PENDING→PAID, payment_intent id |
| schools | `payment_intent.succeeded` | Yes | Yes (book_fee_id only) | `_handle_payment_intent_succeeded` `:244` | BookFee PENDING→PAID |
| schools | `payment_intent.payment_failed` | Yes | Yes (book_fee_id only) | `_handle_payment_intent_payment_failed` `:302` | BookFee.last_payment_failure_reason |
| schools | `customer.subscription.deleted` | **No** | **No** | – | Local status stays at last `updated` value (4 deleted events in ≈30 days) |
| schools | `invoice.payment_failed`, `invoice.paid` | No | No | – | Only visible via the subscription status change |
| schools | `charge.refunded`, `charge.dispute.*`, `payment_intent.requires_action` | No | No | – | – |

**Partial-failure behaviour.**
- *Generic, membership `subscription.created`:* Users update → second Users read → ID update → application update. Any failure is swallowed by `finally: return` (`:434-435`), giving 200 with partial writes and no retry.
- *Generic, `checkout.session.completed`:* stats increment, then tax-receipt invoke. A failure after the increment → 500 → redelivery → second increment (STR-6).
- *School handlers:* single commit per event, so atomic per row; a 500 → Stripe retries.

**Retry/DLQ.** The webhooks are synchronous API Gateway integrations, so Stripe's own retry (up to 3 days) is the only retry. Async Lambdas (scheduler, scanner, tax receipt) have no `EventInvokeConfig`, `DeadLetterConfig` or destination [CONFIRMED `lambda:GetFunctionEventInvokeConfig` → ResourceNotFound for all 13 Stripe-related functions].

---

## 6. Source of truth

| State | Authoritative store (as built) | Writers | Readers / decisions | Notes |
|---|---|---|---|---|
| One-time donation payment | **Stripe** only | – | Session-status endpoint reads Stripe | Locally there are only aggregates (`Products.total_raised/donor_count`) and tax receipts, written by the webhook |
| Scheduled donation payment | **Local** `DonationSchedules.donations[].status` | Synchronous PaymentIntent response (`donation_scheduler/app.py:195`) | Scheduler idempotency (only `pending` is charged) | No webhook reconciliation |
| Book fee payment | **Postgres `BookFee.status`** | School webhook (PAID); admin mark-paid/exempt (`financial_service/app.py:1294-1360` (mark-paid `:1294`, mark-exempt `:1329`)) | Checkout eligibility, admin lists | Refunds never reflected |
| Donation/membership subscription status | **Stripe** (live), mirrored locally | Webhook (broken for updates, deleted not subscribed), SubscriptionFunction after API calls | `GET /v1/subscriptions`, cancel/patch/resume guards read the **local** mirror (`subscription/app.py:333-343`); request-cancellation reads Stripe (`:118`) | Mirror is stale (STR-2/3/4) |
| Membership status | Local `Users.membership_*` | Webhook (created; updated is broken), cancellation approval | App UI and roles [INFERRED] | Programs endpoint was auto-disabled (frozen until re-enabled in Nov 2026, 08 Q-1); `updated` still crashes (STR-2) |
| School tuition subscription | **Postgres `Subscription`** (created only by webhook, by design: `student_application_service/app.py:1890-1895`) | Webhook created/updated; FS/SC/SA write `status` from API responses | Payment-status admin views, discount updates | `deleted` not handled |
| Customer ↔ Stripe customer | **Local** `prod-customer-stripe-accounts` (email, account_name) → customer_id | `_get_or_create_stripe_customer` (×4 copies); `customer_accounts` CRUD API (no role check) | All Stripe-customer lookups | Generic webhook resolves the reverse direction via Stripe `Customer.retrieve` email, not the table (`webhook/app.py:321`) |
| Prices / products | Stripe IDs stored locally (`Products`, `Program.stripe_price_id`, `SchoolSystemSettings`) | Admin endpoints (Stripe first, then DB) | Checkout uses the **client-supplied** `default_price_id` | – |

---

## 7. Issues

| ID | Severity | Issue | Evidence | Impact |
|---|---|---|---|---|
| STR-1 | Critical | Unauthenticated endpoints return **decrypted live Stripe secret keys and webhook secrets** for every account | Deployed `GET /v1/payment-accounts` and `GET /v1/payment-account/{accountName}` → `authorizationType: NONE` (`apigateway:GetMethod`, API `uvk15slksj`); `template.yaml:2898-2917`; no admin check in `payment_account/app.py:94-112` (only write routes call `_require_admin`). Endpoint not called during extraction. Keys not rotated since exposure [OWNER-CONFIRMED, 08 Q-4] | Anyone can obtain keys for all three accounts: charges, refunds, payouts, customer data, webhook forgery. The current keys must be treated as exposed |
| STR-2 | Critical | Generic webhook crashes on **every** `customer.subscription.updated` | `webhook/app.py:455-457` calls `.get("price")` on a list → AttributeError → 500 (`:294-297`); donations 15/15 and programs 7/13 events with `pending_webhooks>0` (Stripe CLI) | Renewals, past_due and cancellation states never reach Users/Subscriptions; Stripe already auto-disabled the programs endpoint because of these failures (STR-3, [OWNER-CONFIRMED, 08 Q-1]) |
| STR-3 | High | Programs (membership) webhook endpoint was **auto-disabled** by Stripe after constant event failures, and has been re-enabled without a code change | `we_1SsW1X…` `disabled` on 2026-11-11, `enabled` on 2026-11-12 (`stripe webhook_endpoints list`); cause and re-enable [OWNER-CONFIRMED, 08 Q-1]; it still subscribes to `customer.subscription.updated`, which crashes (STR-2) | Membership state was frozen while disabled; renewals and status changes still fail, so Stripe can disable the endpoint again [INFERRED from STR-2] |
| STR-4 | High | Endpoint subscriptions do not match handlers; differs per account | Donations lacks `customer.subscription.deleted`, `invoice.paid`, `invoice.payment_failed` (all handled in code); programs subscribes to 2 events only; schools has neither subscription nor handler for `customer.subscription.deleted` (§5) | Canceled subscriptions stay active locally (donations: 28 deletions in ≈30 days, schools: 4); recurring donation totals never updated; stale local guards |
| STR-5 | High | API version drift: three webhook payload versions plus SDK 2024-06-20 plus an unpinned SDK | §1.3; schools endpoint `2022-11-15` while `_period_end_date` reads `items[0].current_period_end` (`stripe_webhook/app.py:83-92`) | [INFERRED from Stripe basil changelog] `next_payment_date` is null for school subscriptions. Payload shapes differ between accounts for the same code |
| STR-6 | High | No event dedup; non-idempotent webhook side effects | `webhook/app.py:139-144,590-609`; tax receipt ID is `randomUUID()` per call (`tax_receipt/app.ts:275`) | Every redelivery double-counts `total_raised/donor_count` and sends another tax receipt |
| STR-7 | High | Generic webhook Lambda timeout is 3 s | Deployed `Timeout: 3` (`lambda:GetFunctionConfiguration`); template sets none (`template.yaml:2540-2546`); handler does KMS + Stripe calls + full Users table scan (`webhook/app.py:222-230`) | Timeouts → 5xx → redelivery → STR-6 duplicates |
| STR-8 | Critical | School approval calls Stripe before the DB commit, with no idempotency keys | `student_application_service/app.py:1849` (charge), `:1896` (subscription), `:1923` (commit); `stripe_service/app.py:233,296` | Commit failure or `create_subscription` error after charging → BookFee rolled back; re-approval charges again; orphan subscription; webhook 500s for 3 days on the missing row |
| STR-9 | High | Scanner creates the subscription, then deletes the pending row; a failed delete or commit recreates it | `subscription_scanner/app.py:179-207`; no EventInvokeConfig (default 2 async retries) | Duplicate tuition subscriptions / double billing |
| STR-10 | High | Scheduled donations: off-session charge without idempotency key; status write errors swallowed; async retries | `donation_scheduler/app.py:186-197,230-238`; EventBridge rule `cron(0 1 * * ? *)` (deployed); no EventInvokeConfig/DLQ | Same-day double charges on retry or write failure; failed runs are lost silently |
| STR-11 | High | Checkout trusts client-supplied account, product, price, product_type and amount; route is unauthenticated | `checkout/app.py:103-161`; `models/checkout.py:10-12`; deployed `POST /v1/checkout/session` → `NONE` | Wrong-account routing; membership purchasable at any price (webhook grants membership by product id, `webhook/app.py:344-347`); Stripe customers created for arbitrary emails |
| STR-12 | High | IDOR on Stripe customer resources: email taken from request, not JWT | `checkout/app.py:240-315` (payment methods, billing portal); `subscription/app.py:92`; `customer_accounts/app.py` has no role/owner check (0 `require_admin`) | Any signed-in user can open another user's Billing Portal (cancel/change subscriptions, cards), list their cards, file cancellations, or rewrite the customer mapping |
| STR-13 | Medium | Test-mode stacks silently fall back to **live** keys | `account.get(field) or account.get("secret_live_key")` in `webhook/app.py:38`, `checkout/app.py:64`, `subscription/app.py:61`, `donation_scheduler/app.py:45`, `scheduled_donation/app.py:50`, `stripe_service/app.py:46`, `book_fee_checkout/app.py:37`, `payment_account/app.py:134`; `product/` and `membership/` do not fall back (`product/app.py:207`, `membership/app.py:119`) | Test/dev stacks (`UseTestMode=true`) can create live charges; inconsistent behaviour |
| STR-14 | Medium | `POST /v1/checkout/setup` always fails | `checkout/app.py:224` passes 3 args to the 2-arg `_get_or_create_stripe_customer` (`:70`) → TypeError; route deployed with `NONE` auth | Card-saving route is broken in prod [INFERRED: no runtime logs read]; the portal does not call it [OWNER-CONFIRMED, 08 Q-15] |
| STR-15 | Medium | Donation fulfilment ignores `payment_status` / async payment methods | `webhook/app.py:565-609` (no `payment_status` check); `checkout.session.async_payment_*` not handled or subscribed; dynamic payment methods enabled (no `payment_method_types`, `checkout/app.py:150`); donations shows `mandate.updated` events | Receipts and totals may be issued for unpaid delayed payments [INFERRED] |
| STR-16 | Medium | Failed payments and dunning not handled | `handle_payment_failed` is `pass` (`webhook/app.py:553-555`); book-fee charge failure only logged (`student_application_service/app.py:1858`); past_due subs exist (programs 1, schools 3; totals re-checked 2026-11-12); `invoice.payment_failed` 11/3/14 in ≈30 days | No member/parent notification or local state for failed renewals. Stripe is on defaults with Smart Retries and sends no customer emails [OWNER-CONFIRMED, 08 Q-5], so nobody notifies the payer [INFERRED] |
| STR-17 | Medium | 3DS / `requires_action` not handled | Off-session PIs `donation_scheduler/app.py:186-193`, `stripe_service/app.py:296-304`; `Subscription.create` without `payment_behavior`/`off_session` (`stripe_service/app.py:215-233`); `payment_intent.requires_action` 4 (donations) / 2 (programs); `incomplete_expired` subs 1/5/8 | Authentication-required payments are treated as declines or expire silently (no Radar/3DS customisation [OWNER-CONFIRMED, 08 Q-5]) |
| STR-18 | Medium | Out-of-order events overwrite newer state | `webhook/app.py:193` (unconditional put); `stripe_webhook/app.py:180-184` (no `created`/version check) | Late retries (e.g. STR-2 backlog) can revert status |
| STR-19 | Medium | Membership `subscription.created` swallows errors and skips the mirror | `webhook/app.py:432-435` (`finally: return`); mirror at `:437-441` unreachable for membership | Partial writes return 200 (no retry); membership subscriptions never in SubscriptionsTable |
| STR-20 | Medium | Stripe-then-DB writes with log-and-continue; cross-account side effects | `subscription/app.py:359-373,439-452,502-511`; approval resets `membership_type` for any account (`:254-258`) | Local mirror diverges; cancelling a donation subscription can strip membership |
| STR-21 | Medium | No refund or dispute handling | No refund/dispute code (grep); `charge.refunded` programs 3, schools 9 in ≈30 days; not subscribed | BookFee stays PAID, donation totals/tax receipts not reversed; disputes visible only in the Dashboard, where they are handled by hand [OWNER-CONFIRMED, 08 Q-5] |
| STR-22 | Medium | Book fee can be paid twice | Auto off-session charge at approval (`student_application_service/app.py:1849`) while parent Checkout is allowed whenever status is PENDING (`financial_service/app.py:1190`); second success ignored (`stripe_webhook/app.py:230-233,287-290`) | Double charge with no automatic refund |
| STR-23 | Low | Mixed and outdated SDKs; deprecated global key pattern | `stripe==10.12.0` (API 2024-06-20) vs unpinned `stripe` (§1.3); `stripe.api_key = …` in every module (e.g. `stripe_service/app.py:107`) | Behaviour differs by Lambda; global mutable key per container |
| STR-24 | Low | Explicit `payment_method_types=["card"]` | `stripe_service/app.py:140`, `book_fee_checkout/app.py:98`, `checkout/app.py:227` | Deviates from the dynamic-payment-methods baseline (stripe-best-practices); deliberate per comments |
| STR-25 | Low | Currency handling inconsistent | Hard-coded `cad` (`stripe_service/app.py:300`, `donation_scheduler/app.py:188`, `book_fee_checkout/app.py:103`); amount-change defaults to `usd` (`subscription/app.py:408`); all live prices are CAD (CLI) | A record missing `currency` would create a USD price. Amounts are integers everywhere (no float issue found) |
| STR-26 | Low | One `webhook_secret` per account; no rotation path | `payment_account/app.py:35`; donations has a second endpoint (GiveWP) with its own secret | Cannot verify more than one endpoint per account; secret exposed via STR-1 |
| STR-27 | Low | PII and Stripe payloads logged | `@logger.inject_lambda_context(log_event=True)` in `checkout/app.py:318`, `subscription/app.py:520`, `stripe_service/app.py:320`, `stripe_webhook/app.py:376`, `book_fee_checkout/app.py:68`; emails in `extra` | Emails and Stripe objects in CloudWatch |
| STR-28 | Low | Generic webhook reads the signature header case-sensitively | `webhook/app.py:263` vs tolerant `stripe_webhook/app.py:387` | A lower-cased header would fail verification [INFERRED] |
| STR-29 | Low | Prod API stage is named `dev` | `template.yaml:2035`; deployed stages `dev`, `Stage`; all webhook URLs contain `/dev/` | Endpoint URLs are misleading; coupled to stage name |
| STR-30 | Low | Customer get-or-create race; mapping overwritten | `checkout/app.py:70-100` (and 3 copies): read → `Customer.create` → unconditional `put_item` | Duplicate Stripe customers; mapping points at the last one created |
| STR-31 | Low | Orphans between Stripe catalogue and DB | `product/app.py:400-445`, `membership/app.py:225-290` (Stripe first; DB failure leaves orphan); old price not archived on product update (`product/app.py:680-681`); program committed before price creation (`classroom_enrollment_service/app.py:801-835`) | Orphan products/prices; programs without `stripe_price_id` |
| STR-32 | Low | Donations account shared with an external GiveWP integration | Enabled endpoint `https://sabeelcenter.ca?give-listener=stripe` (MCP); GiveWP is a separate WordPress system, out of rebuild scope, issuing its own receipts [OWNER-CONFIRMED, 08 Q-2, Q-3] | Two systems act on the same objects and events in one account |
| STR-33 | Low | Live membership product does not match the code's creation path | No product has `metadata.product_type` in any account (CLI), but `membership/app.py:225-228` sets it | Product was created or migrated outside this code [INFERRED] |

---

## 8. Open Questions

| # | Question | Why |
|---|---|---|
| 1 | Confirm each account's **default API version** in the Dashboard (Workbench). Values above are [INFERRED] from event and endpoint `api_version`. Not addressed by the owner's Q-5 answer; carried into Phase 2 (08) | Not exposed by the API |

Questions 2–12 were resolved on 2026-11-12 (08 Q-1 – Q-5; R-8, R-10, R-11, R-12). The membership-channel answer conflicts with the Stripe evidence in §1 (08 conflict C-1).

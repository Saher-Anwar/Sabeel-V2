# 00 – Decisions (target system)

Binding for `docs/proposed/` (deviations → "Requests to other docs"). Inputs: `docs/current/`. Prices: AWS Price List API, ca-central-1, 2026-11-12. All **[PROPOSED]**.
**2026-11-14 (CR-1):** ADR-06 and ADR-07 re-decided; ADR-13 and ADR-14 added; ADR-12 changed in one line. Other ADRs unchanged. Stripe facts come from docs.stripe.com, read 2026-11-14 (organization API keys, Stripe-Context, event destinations, thin events, organization sandboxes, keys/access policies) and the `stripe-best-practices` skill.
**2026-11-15 (CR-2, lead-architect review):** the "Requests to other docs" filed against 00 by docs 01–08 are accepted into ADR-01 – ADR-07, ADR-09, ADR-13, ADR-14 and R-2. Cross-doc names (queues, topics, schedules, secrets, Stripe-facing routes) are fixed in **"Canonical names"** below and bind every doc. Change list: [10-review-log.md](10-review-log.md).

### ADR-01 Compute [PROPOSED]
- **Context:** p99 is 3.9 s (target < 1 s), from VPC cold starts and concurrency-10 throttling at 0.1 RPS avg / 38 peak (NFR-2/4/5/7/26, REQ-1). **Options:** Fargate ✗ no cold starts, −$11/mo, but a 2nd platform, its own SQS poller, image patching · EC2 ✗ manual ops · VPC/non-VPC split ✗ ARC-10/16.
- **Decision:** Lambda only (python3.14, arm64, one zip): `api`, `worker`, `jobs` and `migrate` (Alembic only, invoked by CI, CR-2 from 01 A-7) in private subnets, `auth-triggers` outside; SnapStart on prod `api`; HTTP API; NAT ($40.15/mo in prod with its public IPv4, 08); no interface endpoints (COS-2). **Consequences:** Quota 10 → 1,000 before go-live; reserved concurrency caps DB connections at 54 (01 A-9); p99 fallback is provisioned concurrency, then Fargate.

### ADR-02 Framework and runtime [PROPOSED]
- **Context:** 3 runtimes, 2 Stripe SDKs, SQLModel drift (ARC-18, STR-23, DM-27). **Options:** Django ✗ heavy init · Lambda Web Adapter ✗ extra process, SnapStart undocumented · async ORM ✗ one request per env · SQLModel ✗ DRIFT-M1–M4.
- **Decision:** Python 3.14, FastAPI, Pydantic v2 + pydantic-settings, SQLAlchemy 2 sync + psycopg 3, Alembic, Mangum, Powertools Logger and Metrics (no Tracer SDK; Lambda active tracing on `api`, `worker`, `jobs`; HTTP API access logs), uv, ruff/mypy/import-linter/pytest; ids from stdlib `uuid.uuid7()`; Stripe SDK and API version pinned (STR-5). CR-2 adds the items requested by 04 and 06. **Consequences:** The same ASGI app runs locally, in CI or on Fargate.

### ADR-03 Docker [PROPOSED]
- **Context:** Tests are mandatory; the legacy tests never ran. **Options:** Lambda images ✗ base-image patching + ECR · LocalStack ✗ emulation drift.
- **Decision:** Docker for local dev (Postgres 18, Stripe CLI, optional `aws` profile running the `moto` server) and CI (Testcontainers, zip builds; Playwright browsers installed on the runner); zip artifacts. **Consequences:** No registry.

### ADR-04 Async backbone [PROPOSED]
- **Context:** No DLQs, swallowed failures, UTC crons (ARC-6/20, STR-9/10, MON-4). **Options:** EventBridge bus ✗ no fan-out · Step Functions ✗ approval is 2–3 idempotent steps.
- **Decision:** SQS + DLQ = one-consumer work; **FIFO** where per-object order matters (`stripe-events.fifo`, `outbox.fifo`), standard elsewhere (`notifications`, `ses-events`); a `jobs` sweeper re-enqueues unsent rows every 5 min · Scheduler = time triggers (`America/Toronto`, OQ-A2) · bus = only for ≥ 2 consumers · SNS = ops alarms (MON-1) and the SES event adapter (`ses-events`, because SES cannot publish to SQS) · Step Functions = durable waits or human steps only. Names: "Canonical names". **Consequences:** DLQs alarmed; consumers idempotent.

### ADR-05 Datastore [PROPOSED]
- **Context:** Thousands of rows, 88 MB free RAM, no recovery point, no monitoring or on-call (NFR-10/14/19, ARC-5). **Options:** Aurora Serverless v2 ✗ $51/mo per instance, slow resume · Single-AZ ✗ −$25/mo, but a manual restore · RDS Proxy ✗ +$23/mo · DynamoDB ✗ relational, < 1k items (DM-21).
- **Decision:** RDS PostgreSQL 18 (prod t4g.small Multi-AZ, staging t4g.micro), 14-day PITR, IAM DB auth (ARC-3), one customer-managed KMS key per environment, prod automated backups replicated to ca-west-1 (7 days; CR-2 from 01 A-10, A-13). **No DynamoDB.** S3 `private` + `public-media` (ARC-14). **Consequences:** RPO ≈ 5 min; quarterly restore drill (NFR-13).

### ADR-06 Stripe accounts and API access [PROPOSED] (re-decided 2026-11-14, CR-1)
- **Context:**
  - **Owner:** all accounts sit in one Stripe organization that Sabeel owns; Connect is banned and OAuth is not needed (NFR-27, NFR-28). CR-1 asks for no per-account keys, one org key plus `Stripe-Context`, and more schools over time (FR-15, NFR-29).
  - **As-is:** keys are pasted into DynamoDB and leak through public routes (STR-1, ARC-1, ARC-17); the client picks the account (STR-11). GiveWP shares `donations` (Q-2); membership is on `programs` (Q-1); 313 subscriptions are active.
  - **Stripe docs (read 2026-11-14):** org keys are always `sk_org_` and can be restricted per resource. They work in sandboxes and live mode. Every request needs `Stripe-Version`, and every account-scoped request needs `Stripe-Context`. Organizations have no publishable keys. An org holds at most 75 accounts.
- **Options:** Per-account restricted keys (the previous ADR-06) ✗ violates NFR-29 · Connect ✗ NFR-28 · one unrestricted org key ✗ every resource in every account behind one internet-facing secret · consolidating accounts ✗ needs a subscription and card migration.
- **Decision (a), keys:** two restricted org keys per environment.

| Key | Used by | Permissions (W = write, includes read; R = read) |
|---|---|---|
| `api` | `api` Lambda (internet-facing, synchronous) | W: Checkout Sessions, Customers, SetupIntents, Customer portal. R: PaymentMethods, Products, Prices |
| `worker` | `worker` and `jobs` Lambdas (outbox, events, reconciliation, onboarding checks) | W: PaymentIntents, Subscriptions, Customers, Products, Prices, Coupons. R: Accounts, Events, Event destinations, Invoices, Charges, Refunds, Disputes, Checkout Sessions, SetupIntents, PaymentMethods, Radar early fraud warnings (CR-2, 03 §3.2) |

  - **Never granted to either key:** payouts, transfers, balance, refund writes (refunds stay manual, STR-21), account settings, API keys, webhook or event-destination writes, Connect, Issuing, Treasury.
  - **The internet-facing `api` key cannot move money.** Money moves only in the worker, through the outbox (ADR-11). Catalogue writes also go through the outbox, which closes STR-31.
  - **Permission tuning:** each key ends at the smallest set that passes the sandbox suite. Permissions are added only when a call fails with a 403 (the RAK migration in stripe-best-practices).
  - **Per environment:** prod uses the live org. Staging uses an org sandbox copied from the live org. CI uses its own org sandbox with at least two school accounts. Developers use personal sandboxes and the Stripe CLI (ADR-03).
- **Decision (b), version:** every call sends `Stripe-Version: 2026-10-28.endive`, the latest GA version on 2026-11-14 (later endive months are non-breaking).
  - The version is a single constant in the Stripe adapter. `stripe` is pinned to an exact release in `uv.lock`, and the adapter passes `stripe_version` on every call, so an SDK bump cannot change the version silently.
  - CI fails if the constant differs from the SDK's built-in version.
  - Event payloads are thin and unversioned (ADR-13), so the pin governs API calls only (STR-5, STR-23). Upgrades follow the `upgrade-stripe` skill.
- **Decision (c), context:** only the Stripe adapter may build a `StripeClient` (enforced by an import-lint rule).
  - It exposes `stripe_for(ref)` (implemented as `StripeGateway.call`, 06 §2.4). `ref` is a `StripeAccountRef` loaded from the registry (ADR-07) with status `active` and the environment's mode. Two narrow exceptions (CR-2, 03 §3.1): a `pending` ref is accepted only for the verification operations (`GET /v1/account`, publishable-key probe), and a `deactivated` ref only for clean-up operations (expire a Checkout Session, cancel a PaymentIntent).
  - Every call sets `stripe_context=ref.acct` and `stripe_version`.
  - Context-free (org-level) calls are allow-listed: reading the event destination is the only one.
  - No `Stripe-Account` header anywhere (NFR-28). A recording transport in CI asserts both headers on every request.
- **Decision (d), publishable keys:** stored per account in Postgres as public data. They are returned in the same response as the `client_secret` they belong to (Checkout Session, SetupIntent), so the browser never names an account (STR-11). All `/v1/payment-account*` routes are dropped (ARC-1, API-1, DM-1).
- **Decision (e), lifecycle:**

| Flow | Steps |
|---|---|
| Onboard a school (CR-1/AC-4) | 1. A Stripe org admin adds or creates the account in the org. 2. An org admin registers `acct_…` and `pk_…` in the app (FR-15); the row starts `pending`. 3. The worker calls `GET /v1/account` under that context (03 §3.4): reachable (so an org member), the environment's key mode plus a matching `pk_` prefix (the v1 Account has no `livemode`), country CA, currency `cad`, charges enabled. 4. The org admin runs the publishable-key probe in the portal (03 §3.4). When both pass, the row becomes `active`; otherwise it stays `pending` with the reason. 5. Nothing else: the org destination already covers the account (ADR-13), and the app creates the school's catalogue through the outbox (FR-4) |
| Deactivate | 1. `api` counts the account's live subscriptions in the local mirror (reconciled daily). If any are open, deactivation needs an explicit acknowledgement, because they keep billing in Stripe without being mirrored. 2. In the same transaction the row becomes `deactivated`, its outbox rows are `paused` and its open checkout attempts are `canceled`; `api` then expires the open Checkout Sessions and the outbox cancels off-session PaymentIntents in `requires_action` (clean-up operations, (c)). 3. From then on the adapter refuses the account, new enrolments and checkouts for the school are blocked, and its events are rejected (ADR-13). Removing the account from the Stripe org is a separate manual step. Reactivating means verifying again |
| Migrate the 3 existing accounts (ADR-12) | 1. Seed registry rows with the account IDs (03 §1) and the publishable keys copied from the Dashboard. No secret is read or migrated: the ETL skips the `prod-payment-accounts` key fields. 2. At cutover, enable the org destination, disable the 3 legacy app endpoints, and replay events per account. 3. Roll every per-account secret and restricted key, including the Phase 1 read-only analysis keys, with expiry at the end of the 24 h rollback window. The new values are not copied anywhere (Q-4, NFR-18) unless GiveWP or WordPress needs one (OQ-8). 4. Delete the legacy endpoints. 5. At expiry, delete the `prod-payment-accounts` items and the unused `StripeCredentials` secret, and schedule `alias/sabeel-payment-keys` for deletion (ARC-17) |

- **Decision (f), blast radius of a key that reaches every account:**

| Threat | Control |
|---|---|
| One key reaches every account | Two restricted keys (a). The internet-facing key has no permission to move money or refund |
| Key used from elsewhere | A Stripe access policy on each key: allow only the environment's NAT Elastic IPs (ADR-01) if org keys support access policies (OQ-6); otherwise allow ASN 16509 in CA. Secrets Manager resource policy (ADR-14) |
| A bug targets the wrong account | ADR-07 isolation layers. Stripe object IDs belong to one account, so an existing object fetched under the wrong context returns `resource_missing` [INFERRED from the Stripe-Context docs] |
| Org accounts the app doesn't use | The key can reach any org member [INFERRED: the docs describe no per-account scoping, OQ-7]. The adapter calls only `active` registry rows. Keep the org limited to Sabeel's own accounts (OQ-10) |
| Leak through logs or errors | No `log_event`; Powertools redaction (ADR-02); the adapter strips headers from error messages |
| Compromise | Runbook: rotate the key in the org Dashboard with expiry "Now" → `PutSecretValue` → Lambdas reload within the cache TTL (ADR-14) → review the org security history and the key's request logs |
| Detection | App metrics per key (`StripeApiLatency`, `StripeApiError`, `StripePermissionError`); per key × account × operation through Logs Insights on the `stripe.call` log line (CR-2, 04 O-4: as metrics it would be ≈ 112 series); monthly review of the org security history |

- **Consequences:**
  - No per-account secret exists anywhere.
  - Adding a school needs no secret, no Terraform change and no deploy.
  - Each environment has 2 Stripe API secrets instead of 3 keys plus 3 webhook secrets.
  - An org key is more powerful than any of the old keys, so the (f) controls are mandatory.

### ADR-07 Multi-tenancy [PROPOSED] (re-decided 2026-11-14, CR-1)
- **Context:** CR-1 makes the school the tenant: each school has its own Stripe account, more schools are expected, and no school may act on another school's account (FR-15, NFR-30). Donations and membership stay org-wide. The as-is schema has no school entity [CONFIRMED: no `school` table or `school_id` in the 04 DBML]. Data is in the low thousands of rows (NFR-14). Stripe caps an org at 75 accounts.
- **Options:** Schema per school ✗ N × migrations · DB per school ✗ N × the ADR-05 cost · Postgres RLS ✗ for now: every Lambda would need a per-transaction `SET LOCAL`, and the composite FKs in (c) already block cross-school writes; revisit if OQ-9 says school staff must be isolated from each other's data.
- **Decision (a):** tenant = `school`, in a shared schema. Every school-owned table has `school_id NOT NULL`. Org-wide modules (donations, membership, content) have no `school_id`.
- **Decision (b), registry `stripe_account`:**

| Column / constraint | Rule |
|---|---|
| `id` (PK), `stripe_account_id` | `^acct_[A-Za-z0-9]+$`; unique per `livemode` |
| `livemode` | Must match the environment (prod true; staging and CI false) |
| `purpose` | `donations` · `membership` · `school` |
| `school_id` | FK to `school`; NOT NULL if and only if `purpose = school` (CHECK) |
| `publishable_key` | `pk_live_` or `pk_test_`, matching `livemode` |
| `status` | `pending` → `active` → `deactivated`; returns to `active` only after verifying again. One automatic transition (CR-2, 03 §4): `active` → `pending` (`unreachable`) after 3 consecutive failed health checks |
| `verified_at`, `pk_verified_at`, `deactivated_at`, `created_by`, `updated_by` | Audit (NFR-24); `active` requires both verification timestamps |
| Partial unique indexes | At most 1 `active` row per school, and 1 per purpose for `donations` and `membership` |
| `UNIQUE (id, school_id)` | Target of the composite FKs in (c) |

- **Decision (c), isolation layers (NFR-30):**

| # | Layer | Stops |
|---|---|---|
| 1 | No request carries an account. The server derives it from the resource (enrolment → program → school → active account) or from the purpose (donation → `donations`) | A client-picked account (STR-11) |
| 2 | RBAC role assignments are scoped `org` or `school:<id>`, and ADR-08's deny-by-default check includes the scope | School A staff acting for school B |
| 3 | `stripe_for()` accepts only a `StripeAccountRef` loaded from the registry (`active`, mode matching the environment), never a raw ID (ADR-06) | Injected or deactivated accounts |
| 4 | Composite FK `(school_id, stripe_account_ref) → stripe_account (school_id, id)` on every school-owned Stripe-linked row, outbox included. The worker uses the ref stored on the row and never re-derives it | A school A row bound to school B's account |
| 5 | Event handlers select local rows by `(stripe_account_ref, stripe_object_id)`, with the ref taken from the verified `context` (ADR-13) | An event from account A changing school B's data |
| 6 | Cross-school test suite in CI, using two school accounts in the CI org sandbox: every API, outbox and event path must fail across schools | Regressions |

- **Consequences:**
  - Adding a school = one `school` row + one registry row.
  - The data model gains `school` and `school_id` (Requests).
  - The org's 75-account cap is the ceiling (OQ-9).
  - Rows keep the account they were created on, even if the school later switches accounts.

### ADR-08 Auth [PROPOSED]
- **Context:** Anyone can grant Admin (API-2); Teacher passes admin checks (API-5); identity comes from the body (API-3); the owner wants admin-built roles (FR-11/12). **Options:** Cognito groups/claims ✗ static, revoked only at token expiry · Verified Permissions ✗ an extra service.
- **Decision:** Cognito pool per env (Essentials, staff MFA, PreSignUp phone check, FR-14); access tokens → HTTP API JWT authorizer; `sub` → `app_user`; Postgres permissions per request, deny by default, ownership scoping; only `rbac.manage` assigns roles (C-2); machines use IAM, Stripe signatures, GitHub OIDC. **Consequences:** Immediate revocation; the portal moves to access tokens.

### ADR-09 Environments and delivery [PROPOSED]
- **Context:** Prod, test and Horilla share one account (ARC-12); prod + 1 non-prod (Q-19); Canada preferred (Q-16). **Options:** Shared account ✗ blast radius · us-east-1 ✗ no residency · CodePipeline ✗ more plumbing · workspaces ✗ less explicit.
- **Decision:** `sabeel-staging` + `sabeel-prod` accounts in ca-central-1; Terraform ≥ 1.11 with S3 `use_lockfile`, state per env; GitHub Actions + OIDC: PR → plan, `main` → staging → approval → prod. Workflows `pr.yml`, `main.yml`, `nightly.yml`, `pre-release.yml`; the Stripe sandbox system suite is serialised by a GitHub `concurrency` group (CR-2, 07 §5). **Consequences:** Per-env cost without tags (COS-4).

### ADR-10 Repo layout [PROPOSED]
- **Context:** Code, schema and infra change together; the team is small. **Options:** Split repos ✗ two PRs per change.
- **Decision:** One repo (`app/`, `migrations/`, `infra/`, `tests/`, `.github/`) on `sabeel-v2`; the front end stays separate. **Consequences:** One pipeline.

### ADR-11 Consistency [PROPOSED]
- **Context:** Stripe is charged before commit (STR-8); no idempotency or dedup (NFR-23, STR-6); no capacity locks (DM-10); mirrors drift (STR-2/4). **Options:** Stripe inside the transaction ✗ that is STR-8 · saga engine ✗ steps are idempotent.
- **Decision:** *Strong* (one transaction): seat capacity (`FOR UPDATE`), status-guarded updates, RBAC, sequence numbers (DM-7). *Money:* state + **outbox** row with a deterministic key → SQS → Stripe `Idempotency-Key`. *Webhooks:* `stripe_event` PK dedup → 200 → re-fetch (STR-18). *Eventual:* mirrors (daily reconciliation), emails, receipts; totals by query (DM-13). **Consequences:** Every money path is retry-safe.

### ADR-12 Migration and cutover [PROPOSED]
- **Context:** Thousands of rows (Q-7); the only client changes URL anyway (Q-21/22); keys rotate (Q-4); `dependants` migrates once (Q-9). **Options:** Phased ✗ dual writes · no data ✗ loses history.
- **Decision:** Big-bang, rehearsed twice on a prod copy inside the prod account: freeze → ETL (RDS + 15 DynamoDB tables; mirrors rebuilt from Stripe) → register accounts by ID, enable the org destination, roll legacy keys (ADR-06 e) → re-point Amplify → replay events → reconcile; Cognito migrate-user trigger. **Consequences:** Rollback ≤ 24 h, then fix-forward.

### ADR-13 Stripe event ingestion [PROPOSED] (new 2026-11-14, CR-1)
- **Context:**
  - **As-is:** there is one endpoint per account, and each subscribes to a different set of events (STR-4). Payloads arrive in three versions (STR-5). One endpoint was auto-disabled and nobody noticed (STR-3, MON-3). Events are not deduplicated (STR-6).
  - **Owner:** CR-1 asks for one central path (FR-16).
  - **Stripe docs:** an organization can own an event destination with `events_from=["@organization_members"]`, delivered as a webhook, through EventBridge or through Event Grid, with snapshot or thin payloads. Each event carries `context`, which identifies the originating account. Thin events for v1 resources are GA since `2026-09-30.endive`, and every type this system handles exists in the thin catalog (checked 2026-11-14).
  - **Org-destination limits:** no `issuing_authorization.request`; the destination cannot influence Checkout redirects or `invoice.created` finalization. This system uses none of them.
- **Options:** Per-account endpoints as primary ✗ N secrets and an onboarding step (kept as the fallback) · EventBridge partner source ✗ no Dashboard resend, no local `stripe listen` parity (ADR-03), and ADR-04 has no bus · snapshot payloads ✗ versioned (STR-5) and stale; handlers re-fetch anyway (ADR-11).
- **Decision:** one org-level destination per environment.
  - **Configuration:** `type=webhook_endpoint`, `event_payload=thin`, `events_from=["@organization_members"]`, URL `https://<api-domain>/v1/stripe/events` (no stage name, Q-22, STR-29).
  - **Who creates it:** a Stripe org admin, once per environment, in the Dashboard or with a one-off API call. The signing secret goes straight into Secrets Manager (ADR-14). App code never creates a destination, so no runtime key holds event-destination write.
  - **`enabled_events`:** exactly the handled set (STR-4). The final list is the **22 thin `v1.*` types in 03 §10** (CR-2): the 16 below plus `payment_intent.processing`, `setup_intent.setup_failed`, `refund.updated`, `charge.dispute.updated`, `charge.dispute.closed`, `radar.early_fraud_warning.created`.
    - `v1.checkout.session.completed / .async_payment_succeeded / .async_payment_failed / .expired`
    - `v1.customer.subscription.created / .updated / .deleted`
    - `v1.invoice.paid / .payment_failed / .payment_action_required`
    - `v1.payment_intent.succeeded / .payment_failed / .requires_action`
    - `v1.setup_intent.succeeded`, `v1.charge.refunded`, `v1.charge.dispute.created`

    These cover STR-15, STR-16, STR-17 and STR-21. The Stripe doc owns the list, and every type in it needs a handler.

```
receive(raw_body, sig):                                   # api Lambda
  n = parse_event_notification(raw_body, sig, signing_secret)     # invalid signature -> 400
  if not re.fullmatch(r"acct_[A-Za-z0-9]+", n.context): return reject(n, "bad_context")  # "a/b" paths = Connect (NFR-28)
  if n.livemode != ENV_LIVEMODE:                      return reject(n, "mode")
  acct = registry.get(n.context, n.livemode)                       # cached <= 60 s
  if acct is None:                                    return reject(n, "unknown_account")
  if acct.status != "active":                         return reject(n, acct.status)   # pending / deactivated
  if insert_stripe_event(n.id, acct.id, n.type, n.related_object):  # PK dedup (ADR-11)
      sqs.send("stripe-events.fifo", n.id, group=f"{acct.id}:{n.related_object.id}")
  return 200
reject(n, why): record stripe_event(status="rejected_"+why); metric; return 200
worker(id):  acct, row = stored stripe_event row
             obj = fetch row.related_object under the same context   # the full event only for gap-fill (03 §9 R-1)
             handlers[row.type](acct, obj)
```

- **Handler rules:**
  - Local rows are looked up by `(acct.id, obj.id)` (ADR-07 layer 5).
  - Objects the app did not create (GiveWP, WordPress) are marked `ignored`.
  - Any subscription on the `membership` account sets membership (C-1-proof, carried over from the previous ADR-06).
- **Rejected events still get a 200.** A non-2xx response makes Stripe retry for 3 days and can auto-disable the destination (STR-3). An org destination is shared by every account, so one bad account would cut events for every school. Rejections are recorded, metered and alarmed instead.
- **Operations:**
  - **Health:** a `jobs` task reads the destination every 15 min (worker key, no context) and alarms if `status ≠ enabled` (MON-3).
  - **Alarms:** `rejected_unknown_account` > 0 (an account added to the org but not registered, or a non-app account), signature failures, DLQ depth (ADR-04).
  - **Gaps:** filled by listing events under each active context within Stripe's 30-day window (daily reconciliation, ADR-11; cutover replay, ADR-12).
- **Fallback:** used only if staging shows that org destinations cannot do this, for example if they are not available in org sandboxes (R-9).
  - At onboarding, the worker creates a per-account destination with the org key: `POST /v2/core/event_destinations` with `Stripe-Context`, `events_from=["@self"]`, the same thin list, and URL `/v1/stripe/events/{destination_ref}`.
  - Signing secrets are stored in one Secrets Manager JSON keyed by destination ID. Deactivating an account deletes its destination.
  - This adds event-destination write to the worker key and one secret entry per account. It still meets AC-4, because the app creates the destination, not a person.
  - It is not primary because N secrets and an extra write step at onboarding are more to secure and operate than one destination.
- **Consequences:**
  - One secret, one route and one handler table serve every account, and onboarding needs no Stripe configuration.
  - `POST /v1/webhook/{accountName}` and `/v1/webhook/school` go away (ARC-7, STR-28).
  - The destination is a single point of failure for every account, so the health check and its alarm are mandatory.

### ADR-14 Secrets [PROPOSED] (new 2026-11-14, CR-1)
- **Context:** Today secrets are stored KMS-encrypted in DynamoDB and returned by public routes. An unused `StripeCredentials` secret exists, and test mode falls back to live keys (STR-1, ARC-1, ARC-17, STR-13). Nothing is rotated (NFR-18, STR-26). CR-1 reduces the Stripe secrets to organization-level ones (NFR-29).
- **Options:** SSM SecureString ✗ no resource policies · Lambda env vars ✗ readable by anyone with `GetFunctionConfiguration`, and stripe-best-practices advises against it · Postgres column ✗ that is STR-1's pattern.
- **Decision:** Secrets Manager in each environment's AWS account (ADR-09):

| Secret | Value | Read by | Rotation |
|---|---|---|---|
| `sabeel/<env>/stripe/org-key-api` | `sk_org_…` (`api` permissions) | `api` role | Every 180 days, on staff change, or on suspicion: rotate in the org Dashboard with a 24 h grace → `PutSecretValue` → wait longer than the cache TTL → confirm the old key's request log shows zero use → expire it |
| `sabeel/<env>/stripe/org-key-worker` | `sk_org_…` (`worker` permissions) | `worker` and `jobs` roles | Same |
| `sabeel/<env>/stripe/event-destination-signing-secret` | `whsec_…` | `api` role | Every 180 days: "Roll secret" with up to 7 days of overlap (Stripe signs with both) → `PutSecretValue` |
| RDS-managed master secret (`rds!db-…`), both envs (CR-2, 01 A-6) | Master user password | Break-glass role only | RDS-managed, every 7 days |
| `sabeel/ci/stripe/org-key-api`, `…/org-key-worker`, `…/org-key-harness`, staging account only (CR-2, 07 §5) | CI org-sandbox keys: the real `api` and `worker` shapes, plus a harness key with test-only rights (refunds, destination and account changes in the sandbox) | `ci-test` GitHub OIDC role | Every 180 days |

  - **Access:** each secret has a resource policy that denies `GetSecretValue` to every principal except its readers and a break-glass role. Secrets use the AWS-managed key, and CloudTrail logs every read (NFR-24).
  - **Provisioning:** Terraform creates only the empty secrets. Values are entered out-of-band, never in Terraform state or CI.
  - **Runtime:** Lambdas read secrets through Powertools Parameters with a 5-minute cache.
  - **Rotation is a runbook, not a rotation Lambda:** Stripe documents no API for creating or rotating org keys [UNKNOWN, OQ-11]. The first rotation is rehearsed in staging before go-live.
  - **No per-account Stripe secrets.** Publishable keys are data in Postgres (ADR-07), not secrets. CI uses its own org-sandbox key, read through GitHub OIDC (ADR-09).
- **Consequences:** Adding a school adds no secret. Cost at $0.40 per secret (ca-central-1, Price List API 2026-11-14), plus $0.05 per 10k reads: prod 4 secrets = $1.60/mo, staging 7 (incl. 3 CI keys) = $2.80/mo (CR-2, 08).

## Risks
- **R-1** SnapStart misses p99 → load test, ADR-01 fallbacks.
- **R-2** Prod + staging ≈ $173/mo at 1× incl. Amplify (08 §1; ≈ $163 with the Organization's free tiers) vs the $160 ceiling and $166.67/mo of credits; NAT ≈ 30 % of prod → budgets on the credit per account; savings in 08 §4 (NAT instance −$32, RDS RI −$15) if the owner rejects the overrun (08 OQ 2).
- **R-3** The portal (other repo) must change token, URL, auth flow → cutover gated on it.
- **R-4** New accounts: Lambda quota 10, SES sandbox, credits → raise at creation (REQ-1, Q-28).
- **R-5** Discount config (FR-10) could reprice 229 live subs → golden tests vs `financial_service`.
- **R-6** The org destination is shared by every account; if Stripe disables it, every school loses events → always 200 after verification, 15-min health alarm, 30-day per-account backfill (ADR-13).
- **R-7** One org key reaches every account in the org, including accounts the app does not use → two restricted keys, no money movement on the `api` key, access policy (OQ-6), rotation runbook (ADR-06 f, ADR-14).
- **R-8** Rolling the legacy per-account keys at cutover breaks GiveWP or the WordPress membership form if they share those keys → confirm before cutover (OQ-8) and hand them new keys outside the app.
- **R-9** Org keys, org destinations, org sandboxes and v1 thin events (GA 2026-09-30) are recent → prove the whole path in the staging org sandbox first; if org destinations fail there, use the ADR-13 fallback.
- **R-10** Data isolation between schools relies on application layers, not RLS (ADR-07) → cross-school CI suite; revisit after OQ-9.

## Open Questions
- **OQ-1** C-1: is membership sold in-app?
- **OQ-2** Q-18 cause; migration-window length; DNS host for `sabeelcenter.ca`.
- **OQ-3** Do credits cover the new accounts (Q-27)? Rotate keys before cutover (Q-4)?
- **OQ-4** 08 lists Q-19 as open yet answers it (used here); Q-23 still open.
- **OQ-5** Owner: **confirm that organization API keys and the `Stripe-Context` header are acceptable under the no-Connect policy** (NFR-28). They create no connected accounts, use no OAuth and send no `Stripe-Account` header. However, Stripe documents `Stripe-Context` as superseding `Stripe-Account`. ADR-06, ADR-07 and ADR-13 depend on the answer.
- **OQ-6** Can access policies (IP allowlist or ASN) be attached to org keys? The Stripe docs describe them only for account keys.
- **OQ-7** Can an org key be limited to a subset of the org's accounts? The docs describe only per-resource restrictions.
- **OQ-8** Which Stripe keys do GiveWP (`donations`) and the WordPress membership form (`programs`) use? See R-8.
- **OQ-9** How many schools are planned? Must school staff be isolated from other schools' data (this decides RLS, R-10)? Can a parent or student belong to two schools?
- **OQ-10** Does the Stripe org contain accounts the app must never touch? Their events would raise unknown-account alarms (ADR-13).
- **OQ-11** Does Stripe offer an API to create or rotate org keys, which would allow a Secrets Manager rotation Lambda (ADR-14)?

## Canonical names (binding, CR-2 2026-11-15)

Every doc uses these names. A new queue, topic, schedule, secret or Stripe-facing route is added here first.

| Kind | Name | Purpose | Owner doc |
|---|---|---|---|
| SQS FIFO + FIFO DLQ | `stripe-events.fifo` | Event ids; group = `{account_ref}:{related_object_id}`, dedup = `evt_` id | 03 §6 |
| SQS FIFO + FIFO DLQ | `outbox.fifo` | Outbox row ids (`stripe_call` and `domain` ops, incl. `placement`, `account_verify`); group = `outbox.group_key` | 03 §8, 05 |
| SQS standard + DLQ | `notifications` | `notification` row ids (every email) | 04 §1 |
| SQS standard + DLQ | `ses-events` | SES bounce, complaint, reject events from SNS `ses-events` | 04 N-7 |
| SQS standard | `scheduler-dlq` | Undelivered Scheduler invocations | 01 §4 |
| SNS | `ops-critical`, `ops-warning` | Sev1 and Sev2 alarms, Budgets | 04 §2.4 |
| SNS | `ses-events` | SES event adapter → SQS `ses-events` | 04 N-7 |
| Schedule (`jobs`) | `outbox-sweeper` every 5 min | Re-enqueue `pending` outbox, `received` stripe_event and `queued` notification rows older than 2 min; emits the outbox gauges | 01 A-2 |
| Schedule | `synthetic-check` every 5 min | `GET /v1/health` on the public domain | 04 O-6 |
| Schedule | `destination-health` every 15 min | Read the org event destination | ADR-13 |
| Schedule | `reconciliation` daily 03:30 | 03 §9, per active account | 03 §9 |
| Schedule | `housekeeping` daily 04:30 | Retention purges (05 §7), poll open/close (legacy PollScheduler), saved cards expiring within 90 days (03 F-04) | 05 §7 |
| Schedule | `scheduled-donations` daily 06:00 | Due donation schedule items → outbox | 03 U-3 |
| Schedule | `tuition-scanner` daily 07:00 | Due `scheduled` subscriptions and term-end cancellations → outbox | 03 U-8 |
| Secrets | ADR-14 table | 3 Stripe secrets per env, RDS master, 3 CI keys (staging) | ADR-14 |
| Routes | `POST /v1/stripe/events`; `/v1/checkout-sessions[/{id}]`; `/v1/setup-intents`; `/v1/student-applications/{id}/setup-intents`; `/v1/book-fees/{id}/checkout-sessions`; `/v1/billing-portal-sessions`; `/v1/payment-methods`; `/v1/admin/stripe-accounts[/{id}[/verify\|/probe\|/confirm-probe\|/deactivate\|/reconcile]]`; `/v1/admin/stripe-events`; `/v1/operations/{id}` | Every Stripe-facing route; the id returned by a checkout or setup route is the `payment_attempt` id, and its `GET` is the status poll | 02 §3.1 |

## Requests to other docs
All items below were resolved on 2026-11-15 (CR-2); the outcome per item is in [10-review-log.md](10-review-log.md). Items for docs that do not exist yet (Security, Migration, front end) are carried in the hand-off register of [10-review-log.md](10-review-log.md) §3; [09-plan.md](09-plan.md) is the combined plan.
- **Architecture/Data model:** inventory + diagram; RBAC, `outbox`, `stripe_event`, discounts (FR-10), DynamoDB map, FK indexes (DM-18).
- **API/Stripe:** access tokens, `Idempotency-Key`, server-side prices (STR-11, API-6, API-8), drop Q-15 routes; dunning (STR-16), refunds (STR-21), DM-5, STR-22.
- **Security/Ops/Cost/Migration:** close ARC-1, API-2–9, STR-12; alarms (MON-1, MON-3, MON-4, MON-5, MON-6), NFR-24; verify the monthly cost (now 08: $173.09 at 1×); ETL runbook.

From CR-1 (ADR-06, ADR-07, ADR-13, ADR-14), each downstream doc must cover:

| Doc | Must cover |
|---|---|
| Data model | `school`; `stripe_account` with the ADR-07 (b) constraints; `school_id` and the composite FK on every school-owned Stripe-linked table, outbox included; `stripe_event` (+ `stripe_account_ref`, `livemode`, `status` incl. `rejected_*` / `ignored`); customer mapping keyed by `(stripe_account_ref, app_user)`; RBAC assignment scope; drop `PaymentAccount` |
| API | Drop `/v1/payment-account*` and `/v1/webhook/*`. Add `POST /v1/stripe/events` and `/v1/admin/stripe-accounts` (register, verify status, deactivate; FR-15). Responses that return a `client_secret` also return `publishable_key`. No request body or path carries an account |
| Stripe | Per-key permission matrix proven in the CI org sandbox (403-driven); final `enabled_events` with one handler each; handling of GiveWP and WordPress objects; the `GET /v1/account` verification rules; runbooks for onboarding, deactivation and the legacy-key roll at cutover |
| Security | Secret resource policies; Stripe access policies (OQ-6); org-key compromise runbook; org Dashboard roles and 2FA; scoped RBAC (ADR-07 layer 2 inside the ADR-08 check) |
| Ops/Monitoring | Alarms for destination status, rejected events by reason, signature failures and DLQ depth; Stripe metrics per key × account; monthly review of the org security history |
| Testing | Recording transport asserting `Stripe-Version` and `Stripe-Context` on every call; cross-school suite (ADR-07 layer 6); thin-event handler contract tests with `stripe listen` / `stripe trigger` |
| Cost | Secrets Manager drops to 3 secrets per environment ($1.20/mo) |
| Migration | ADR-06 (e) migration steps inside the ADR-12 runbook; resolve OQ-8 before the rehearsal |
| Front end (other repo, R-3) | Read `publishable_key` from session and intent responses instead of calling `/v1/payment-account/{accountName}/public-key` |

## Decisions summary

| # | Decision | Choice | Key reason | Requirements addressed |
|---|---|---|---|---|
| 1 | Compute | Lambda only (python3.14, arm64, one zip): api/worker/jobs/migrate in VPC, auth-triggers outside; prod api 1 GB + SnapStart (≈ $5/mo); HTTP API with route throttles; NAT GW in prod ($40.15/mo incl. IPv4), t4g.nano NAT instance in staging (≈ $8/mo) | One platform with managed SQS/Scheduler, patched runtime, scale-to-zero; Fargate (≈ $31/mo prod) is the p99 fallback | NFR-2/4/5/7/25/26, REQ-1/2, ARC-4, ARC-9, ARC-10, ARC-16, ARC-21, COS-2, STR-7 |
| 2 | Framework/runtime | Python 3.14, FastAPI, Pydantic v2, SQLAlchemy 2 (sync) + psycopg 3, Alembic (fresh baseline), Mangum, Powertools (no `log_event`, PII redaction), uv | One stack and SDK pin; SnapStart-safe adapter; Lambda Web Functions are Node.js-only | ARC-8, ARC-18, STR-5, STR-23, DM-27, API-17, NFR-5, NFR-21 |
| 3 | Docker | Local dev (compose: Postgres 18, Stripe CLI) + CI (Testcontainers; zip built in the Lambda arm64 image) only; zip artifacts | AWS-patched runtime; no registry | Automated-testing constraint, ARC-18 |
| 4 | Async | SQS (+DLQ) for work: FIFO `stripe-events.fifo` and `outbox.fifo`, standard `notifications` and `ses-events`; EventBridge Scheduler (`America/Toronto`) for time; SNS for alarms and the SES event adapter; no bus or Step Functions yet | One rule per tool; DLQ everywhere; per-object order for money | ARC-6, ARC-20, STR-9, STR-10, MON-1, MON-4, NFR-19 |
| 5 | Datastore | RDS PostgreSQL 18: prod t4g.small Multi-AZ ($51/mo), staging t4g.micro ($13/mo), 14-day PITR, IAM DB auth, data CMK, prod backups replicated to ca-west-1; no Proxy; no DynamoDB; S3 `private` (aid documents, receipts, versioned, presigned) + `public-media` per env | Tiny relational data; failover without on-call | NFR-10/13/14/26, ARC-3, ARC-4, ARC-5, ARC-14, DM-8, DM-15–21, DM-26, DM-28 |
| 6 | Stripe access | Keep the accounts (one per school + donations + membership) in the Sabeel org, no Connect. Two restricted org keys per env (`api`: sessions and customers, no money movement; `worker`: money movement via outbox). One adapter sets `Stripe-Context` (registry refs only) and `Stripe-Version: 2026-10-28.endive` on every call. Publishable key returned with each `client_secret`. Org sandboxes for staging and CI. Legacy per-account keys rolled at cutover, never stored again | CR-1: no per-account secrets; one key set serves every school; least privilege limits the org-wide blast radius | FR-6/9, FR-15, NFR-18, NFR-27, NFR-28, NFR-29, ARC-1, ARC-17, STR-1, STR-5, STR-11, STR-13, STR-23, STR-31, API-1, DM-1, C-1 |
| 7 | Tenancy | Tenant = school; shared schema with `school_id`; `stripe_account` registry (≤ 1 active account per school); 6 isolation layers incl. composite FKs and RBAC scope; no RLS yet | CR-1: a school can never act on another school's account | FR-15, NFR-30, STR-11, STR-20 |
| 8 | Auth | Cognito per env (Terraform, Essentials, TOTP for staff), access tokens, Postgres RBAC (code-defined permissions, admin-built roles), `sub` as identity | Admin-built roles; immediate revocation | FR-11/12/14, API-2, API-3, API-4, API-5, API-7, API-9, ARC-2, ARC-13, ARC-15, STR-12, DM-4, DM-9, DM-35, C-2 |
| 9 | Envs/accounts/CI | staging + prod accounts in the existing Organization (Q-28), ca-central-1, Terraform S3 state with `use_lockfile` and `prevent_destroy`, GitHub Actions + OIDC, one artifact promoted, one AWS Budget per account | Isolation, per-env cost, Canada | NFR-22, NFR-25, ARC-11, ARC-12, COS-1, COS-3, COS-4, COS-5, MON-2, STR-29, D-1–D-11 |
| 10 | Repo | Single repo: app + infra + migrations + tests | One PR per change | Drift (D-*), automated testing |
| 11 | Consistency | Postgres transactions + `FOR UPDATE`/status guards; outbox + deterministic Stripe idempotency keys (stored Stripe id checked after 24 h); `stripe_event` dedup + re-fetch; client `Idempotency-Key`; `version` column; daily reconciliation; jobs unique per (job, date) | Money never moves inside a transaction | NFR-12, NFR-23, STR-2, STR-6, STR-8, STR-9, STR-10, STR-18, STR-22, DM-2, DM-3, DM-6, DM-7, DM-10, DM-11, DM-13, DM-14, API-10, API-11 |
| 12 | Migration/cutover | Big-bang, rehearsed twice (PII stays in prod account); ETL all data, receipts keep numbers, mirrors rebuilt from Stripe; lazy Cognito migration then bulk import; Stripe event replay; legacy read-only 30 days | Tiny data; the one client must switch anyway | NFR-3, NFR-15, NFR-17, NFR-18, Q-2, Q-4, Q-6–Q-9, Q-21, Q-22 |
| 13 | Stripe events | One org-level thin webhook destination per env (`@organization_members`), 22 enabled `v1.*` types (03 §10); `context` checked against the registry; unknown, pending or deactivated → 200, recorded, alarmed; destination health checked every 15 min; fallback = per-account destinations created by the worker | One secret and route for every account; onboarding needs no Stripe configuration | FR-8, FR-16, NFR-28, ARC-7, MON-3, STR-3, STR-4, STR-5, STR-7, STR-15, STR-16, STR-17, STR-21, STR-26, STR-28, STR-29 |
| 14 | Secrets | Secrets Manager: 2 org keys + 1 signing secret per env, plus the RDS-managed master secret and 3 CI sandbox keys (staging); resource policies scoped to the reader roles; values set out-of-band; rotation runbook (180 days, on staff change or suspicion) | Least privilege; no secret per account | NFR-18, NFR-29, ARC-1, ARC-17, STR-1, STR-13, STR-26 |

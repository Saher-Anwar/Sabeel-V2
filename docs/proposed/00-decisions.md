# 00 – Decisions (target system)

Binding for `docs/proposed/` (deviations → "Requests to other docs"). Inputs: `docs/current/`. Prices: AWS Price List API, ca-central-1, 2026-11-12; re-priced for us-east-1 on 2026-12-05 (08 P2-23, 08 §1). All **[PROPOSED]**.
**2026-11-14 (CR-1):** ADR-06 and ADR-07 re-decided; ADR-13 and ADR-14 added; ADR-12 changed in one line. Other ADRs unchanged. Stripe facts come from docs.stripe.com, read 2026-11-14 (organization API keys, Stripe-Context, event destinations, thin events, organization sandboxes, keys/access policies) and the `stripe-best-practices` skill.
**2026-12-04 onward (owner answers):** open questions answered by the owner are recorded in `../current/08-answers.md` "Phase 2 owner answers" (P2-n) and marked Resolved below.
**2026-11-15 (CR-2, lead-architect review):** the "Requests to other docs" filed against 00 by docs 01–08 are accepted into ADR-01 – ADR-07, ADR-09, ADR-13, ADR-14 and R-2. Cross-doc names (queues, topics, schedules, secrets, Stripe-facing routes) are fixed in **"Canonical names"** below and bind every doc. Change list: [10-review-log.md](10-review-log.md).
**2026-12-05 (CR-3, environments and Phase 3 gaps):** ADR-09 adds on-demand dev stacks in a separate dev AWS account; ADR-10 notes the new repo; R-4 and OQ-6 updated. Owner answers P3-1 – P3-7 and the full change list: [cr-3-environments.md](cr-3-environments.md).

### ADR-01 Compute [PROPOSED]
- **Context:** p99 is 3.9 s (target < 1 s), from VPC cold starts and concurrency-10 throttling at 0.1 RPS avg / 38 peak (NFR-2/4/5/7/26, REQ-1). **Options:** Fargate ✗ no cold starts, −$11/mo, but a 2nd platform, its own SQS poller, image patching · EC2 ✗ manual ops · VPC/non-VPC split ✗ ARC-10/16.
- **Decision:** Lambda only (python3.14, arm64, one zip): `api`, `worker`, `jobs` and `migrate` (Alembic only, invoked by CI, CR-2 from 01 A-7) in private subnets, `auth-triggers` outside; SnapStart on prod `api`; HTTP API; NAT ($36.50/mo in prod with its public IPv4, 08); no interface endpoints (COS-2). **Consequences:** Quota 10 → 1,000 before go-live; reserved concurrency caps DB connections at 56 (01 A-9); p99 fallback is provisioned concurrency, then Fargate; one NAT, so losing its AZ stops egress until a manual switch (accepted by the owner, 08 P2-13; 01 AR-1).

### ADR-02 Framework and runtime [PROPOSED]
- **Context:** 3 runtimes, 2 Stripe SDKs, SQLModel drift (ARC-18, STR-23, DM-27). **Options:** Django ✗ heavy init · Lambda Web Adapter ✗ extra process, SnapStart undocumented · async ORM ✗ one request per env · SQLModel ✗ DRIFT-M1–M4.
- **Decision:** Python 3.14, FastAPI, Pydantic v2 + pydantic-settings, SQLAlchemy 2 sync + psycopg 3, Alembic, Mangum, Powertools Logger and Metrics (no Tracer SDK; Lambda active tracing on `api`, `worker`, `jobs`; HTTP API access logs), uv, ruff/mypy/import-linter/pytest; ids from stdlib `uuid.uuid7()`; Stripe SDK and API version pinned (STR-5). CR-2 adds the items requested by 04 and 06. **Consequences:** The same ASGI app runs locally, in CI or on Fargate.

### ADR-03 Docker [PROPOSED]
- **Context:** Tests are mandatory; the legacy tests never ran. **Options:** Lambda images ✗ base-image patching + ECR · LocalStack ✗ emulation drift.
- **Decision:** Docker for local dev (Postgres 18, Stripe CLI, optional `aws` profile running the `moto` server) and CI (Testcontainers, zip builds; Playwright browsers installed on the runner); zip artifacts. **Consequences:** No registry.

### ADR-04 Async backbone [PROPOSED]
- **Context:** No DLQs, swallowed failures, UTC crons (ARC-6/20, STR-9/10, MON-4). **Options:** EventBridge bus ✗ no fan-out · Step Functions ✗ approval is 2–3 idempotent steps.
- **Decision:** SQS + DLQ = one-consumer work; **FIFO** where per-object order matters (`stripe-events.fifo`, `outbox.fifo`), standard elsewhere (`notifications`, `ses-events`, `ops-alerts`); a `jobs` sweeper re-enqueues unsent rows every 5 min · Scheduler = time triggers (`America/Halifax`, 08 P2-20) · bus = only for ≥ 2 consumers · SNS = ops alarms (MON-1: `ops-critical` emails one shared admin address; both topics feed SQS `ops-alerts` for the portal's notifications dropdown, 08 P2-12) and the SES event adapter (`ses-events`, because SES cannot publish to SQS) · Step Functions = durable waits or human steps only. Names: "Canonical names". **Consequences:** DLQs alarmed; consumers idempotent.

### ADR-05 Datastore [PROPOSED]
- **Context:** Thousands of rows, 88 MB free RAM, no recovery point, no monitoring or on-call (NFR-10/14/19, ARC-5). **Options:** Aurora Serverless v2 ✗ $51/mo per instance, slow resume · Single-AZ ✗ −$25/mo, but a manual restore · RDS Proxy ✗ +$23/mo · DynamoDB ✗ relational, < 1k items (DM-21).
- **Decision:** RDS PostgreSQL 18 (prod t4g.small Multi-AZ, staging t4g.micro), 14-day PITR, IAM DB auth (ARC-3), one customer-managed KMS key per environment; backups stay in us-east-1, with no cross-Region copy and no multi-Region key (owner decision, 08 P2-23; replaces the CR-2 copy from 01 A-10, A-13). **No DynamoDB.** S3 `private` + `public-media` (ARC-14). **Consequences:** RPO ≈ 5 min; quarterly restore drill (NFR-13); a region outage waits for AWS (R-12).

### ADR-06 Stripe accounts and API access [PROPOSED] (re-decided 2026-11-14, CR-1)
- **Context:**
  - **Owner:** all accounts sit in one Stripe organization that Sabeel owns; Connect is banned and OAuth is not needed (NFR-27, NFR-28). CR-1 asks for no per-account keys and one org key plus `Stripe-Context` (FR-15, NFR-29). Its "add a new school" criterion is withdrawn: there is one school (08 P2-7).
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
  - **Per environment:** prod uses the live org. Staging uses an org sandbox copied from the live org. CI uses its own org sandbox with the three app accounts plus one unregistered account. Developers use personal sandboxes and the Stripe CLI (ADR-03).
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
| Register an account (FR-15: a replacement or a future app account; 08 P2-5, P2-7) | 1. A Stripe org admin adds or creates the account in the org. 2. An org admin registers `acct_…` and `pk_…` in the app (FR-15); the row starts `pending`. 3. The worker calls `GET /v1/account` under that context (03 §3.4): reachable (so an org member), the environment's key mode plus a matching `pk_` prefix (the v1 Account has no `livemode`), country CA, currency `cad`, charges enabled. 4. The org admin runs the publishable-key probe in the portal (03 §3.4). When both pass, the row becomes `active`; otherwise it stays `pending` with the reason. 5. Nothing else: the org destination already covers the account (ADR-13). For a replacement `school` account, the app recreates the program products and prices through the outbox (FR-4) |
| Deactivate | 1. `api` counts the account's live subscriptions in the local mirror (reconciled daily). If any are open, deactivation needs an explicit acknowledgement, because they keep billing in Stripe without being mirrored. 2. In the same transaction the row becomes `deactivated`, its outbox rows are `paused` and its open checkout attempts are `canceled`; `api` then expires the open Checkout Sessions and the outbox cancels off-session PaymentIntents in `requires_action` (clean-up operations, (c)). 3. From then on the adapter refuses the account, new enrolments and checkouts for the school are blocked, and its events are rejected (ADR-13). Removing the account from the Stripe org is a separate manual step. Reactivating means verifying again |
| Migrate the 3 existing accounts (ADR-12) | 1. Seed registry rows with the account IDs (03 §1) and the publishable keys copied from the Dashboard, and put the org's non-app accounts on the ignore list (08 P2-5) before the org destination is enabled. No secret is read or migrated: the ETL skips the `prod-payment-accounts` key fields. 2. At cutover, enable the org destination, disable the 3 legacy app endpoints, and replay events per account. 3. Roll every per-account secret and restricted key, including the Phase 1 read-only analysis keys, with expiry 24 h later (a grace period for GiveWP to switch keys, OQ-8; there is no rollback window, 08 P2-8), and change the legacy prod DB password (DM-26). These are the first rotations: nothing is rotated before cutover (08 P2-3, R-11). The new values are not copied anywhere (Q-4, NFR-18). One exception: if the website team's check finds that GiveWP uses a pasted key, a Stripe org admin issues it a new restricted key on `donations`, handed to the website team and never stored in the app (OQ-8, 08 P2-4). 4. Delete the legacy endpoints. 5. At expiry, delete the `prod-payment-accounts` items and the unused `StripeCredentials` secret, and schedule `alias/sabeel-payment-keys` for deletion (ARC-17) |

- **Decision (f), blast radius of a key that reaches every account:**

| Threat | Control |
|---|---|
| One key reaches every account | Two restricted keys (a). The internet-facing key has no permission to move money or refund |
| Key used from elsewhere | A Stripe access policy on each key: allow only the environment's NAT Elastic IPs (ADR-01) if org keys support access policies (OQ-6); otherwise no network restriction, accepted by the owner with compensating controls (08 P2-51, R-14): restricted keys with the minimum permissions (03 §3.2), the app's Stripe-call alarms (04 §2.4), Stripe-side alerts where Stripe offers them [UNKNOWN which], and a weekly review of Stripe API activity by an admin. Secrets Manager resource policy (ADR-14) |
| A bug targets the wrong account | ADR-07 isolation layers. Stripe object IDs belong to one account, so an existing object fetched under the wrong context returns `resource_missing` [INFERRED from the Stripe-Context docs] |
| Org accounts the app doesn't use | The key can reach any org member [INFERRED: the docs describe no per-account scoping, OQ-7]. The adapter calls only `active` registry rows. The owner keeps non-app accounts in the org (08 P2-5): they go on the ignore list (`stripe_account_ignored`), their events are dropped without an alarm, and the key's reach to them is accepted (R-7) |
| Guest checkout abused (card testing, junk sessions; 08 P2-14) | Donation products and `mode=payment` only; a single-use Turnstile token verified server-side; route throttle 2 rps / burst 5; no Customer created; Stripe Radar on Checkout |
| Leak through logs or errors | No `log_event`; Powertools redaction (ADR-02); the adapter strips headers from error messages |
| Compromise | Runbook: rotate the key in the org Dashboard with expiry "Now" → `PutSecretValue` → Lambdas reload within the cache TTL (ADR-14) → review the org security history and the key's request logs |
| Detection | App metrics per key (`StripeApiLatency`, `StripeApiError`, `StripePermissionError`); per key × account × operation through Logs Insights on the `stripe.call` log line (CR-2, 04 O-4: as metrics it would be ≈ 112 series); monthly review of the org security history |

- **Consequences:**
  - No per-account secret exists anywhere.
  - Registering or replacing an account needs no secret, no Terraform change and no deploy.
  - Each environment has 2 Stripe API secrets instead of 3 keys plus 3 webhook secrets.
  - An org key is more powerful than any of the old keys, so the (f) controls are mandatory.

### ADR-07 Multi-tenancy [PROPOSED] (re-decided 2026-11-14, CR-1; simplified 2026-12-05, 08 P2-7)
- **Context:** There is one school and no more are planned (08 P2-7 [OWNER-CONFIRMED]). Its programs (weekday, weekend; some families attend both) are attendance options with their own prices and Stripe products, not schools. CR-1 still applies: three Stripe accounts by purpose (`donations`, `membership`, `school`) in one org, reached with org keys, and no flow may act on another purpose's account (FR-15, NFR-30). The as-is schema has no school entity [CONFIRMED: no `school` table or `school_id` in the 04 DBML]. Data is in the low thousands of rows (NFR-14).
- **Options:** Multi-school tenancy (`school_id` on every table, school-scoped RBAC, school composite FKs; the 2026-11-14 decision) ✗ there is one school, and Phase 2 designs for the measured scale · Schema or DB per school ✗ same reason · Postgres RLS ✗ nothing to separate.
- **Decision (a):** no tenant. One shared schema, with no `school` table and no `school_id`. Staff routes sit under `/v1/school/…` (02 C-3). A second school later would need a schema migration (accepted, 08 P2-7).
- **Decision (b), registry `stripe_account`:**

| Column / constraint | Rule |
|---|---|
| `id` (PK), `stripe_account_id` | `^acct_[A-Za-z0-9]+$`; unique per `livemode` |
| `livemode` | Must match the environment (prod true; staging and CI false) |
| `purpose` | `donations` · `membership` · `school` |
| `publishable_key` | `pk_live_` or `pk_test_`, matching `livemode` |
| `status` | `pending` → `active` → `deactivated`; returns to `active` only after verifying again. One automatic transition (CR-2, 03 §4): `active` → `pending` (`unreachable`) after 3 consecutive failed health checks |
| `verified_at`, `pk_verified_at`, `deactivated_at`, `created_by`, `updated_by` | Audit (NFR-24); `active` requires both verification timestamps |
| Partial unique index | At most 1 `active` row per purpose |
| Ignore list | Org accounts the app never uses sit in `stripe_account_ignored` (08 P2-5, ADR-13) |

- **Decision (c), account isolation layers (NFR-30):**

| # | Layer | Stops |
|---|---|---|
| 1 | No request carries an account. The server derives it from the flow's purpose: tuition and book fees → `school`, donations → `donations`, membership → `membership` | A client-picked account (STR-11) |
| 2 | Deny-by-default RBAC (ADR-08); role assignments have no scope | Staff acting outside their role |
| 3 | `stripe_for()` accepts only a `StripeAccountRef` loaded from the registry (`active`, mode matching the environment), never a raw ID (ADR-06) | Injected or deactivated accounts |
| 4 | Every Stripe-linked row stores `stripe_account_ref` (FK), outbox included, and billing children reference their parents through `(…, stripe_account_ref)` (05 §3). The worker uses the ref stored on the row and never re-derives it | A row bound to the wrong account; an attempt using another account's customer |
| 5 | Event handlers select local rows by `(stripe_account_ref, stripe_object_id)`, with the ref taken from the verified `context` (ADR-13) | An event from one account changing another account's rows |
| 6 | Account-isolation suite in CI on the three app accounts in the CI org sandbox: each money path calls only its purpose's account, and cross-account references are refused | Regressions |

- **Consequences:**
  - No `school` table and no `school_id`; the 2026-11-14 composite FKs, RBAC scopes and cross-school suite are gone (08 P2-7 supersedes P2-6).
  - Replacing an account = register the new one, then deactivate the old one (ADR-06 e).
  - Rows keep the account they were created on, even after the account is replaced.
  - Adding a second school later needs a migration: a `school` table, a backfilled `school_id` and scoped roles.

### ADR-08 Auth [PROPOSED]
- **Context:** Anyone can grant Admin (API-2); Teacher passes admin checks (API-5); identity comes from the body (API-3); the owner wants admin-built roles (FR-11/12). **Options:** Cognito groups/claims ✗ static, revoked only at token expiry · Verified Permissions ✗ an extra service.
- **Decision:** Cognito pool per env (Essentials, staff MFA, PreSignUp phone check, FR-14); access tokens → HTTP API JWT authorizer; `sub` → `app_user` (the verified `email` claim from a Pre Token Generation trigger creates or links the row, CR-7); Postgres permissions per request, deny by default, ownership scoping; only `rbac.manage` assigns roles (C-2); a role may be limited to program types (08 P2-42); machines use IAM, Stripe signatures, GitHub OIDC. **Consequences:** Immediate revocation; the portal moves to access tokens.

### ADR-09 Environments and delivery [PROPOSED]
- **Context:** Prod, test and Horilla share one account (ARC-12); prod + 1 non-prod (Q-19); Canada preferred (Q-16), but the owner keeps everything in us-east-1 (08 P2-23); the owner wants staging and prod as two deployments in the existing account (08 P2-25). **Options:** Separate staging and prod accounts ✗ owner decision (08 P2-25) · one new account for both ✗ owner chose the existing account (08 P2-25) · ca-central-1 ✗ owner chose us-east-1 (08 P2-23) · second region ✗ owner decision (08 P2-23) · CodePipeline ✗ more plumbing · workspaces ✗ less explicit.
- **Decision:** Staging and prod are two deployments in the existing (legacy) AWS account, an Organization member, in us-east-1 (08 P2-23, P2-25). Each has its own subnets in the account's one VPC (CR-5), RDS, Cognito pool, KMS key, secrets, queues and roles; every resource name starts `sabeel-<env>-` and carries the `Environment` tag; each env's CI apply role, and every role it creates, has a permissions boundary limited to that env (01 §8.1). Terraform ≥ 1.11 with one S3 state bucket and S3 `use_lockfile`, state per env; GitHub Actions + OIDC: PR → plan, `main` → staging → approval → prod. Workflows `pr.yml`, `main.yml`, `nightly.yml`, `pre-release.yml`; the Stripe sandbox system suite is serialised by a GitHub `concurrency` group (CR-2, 07 §5). **Dev (CR-3, P3-1):** on-demand stacks, one per developer, in a separate dev AWS account: names `sabeel-dev-<name>-`, root `infra/envs/dev/`, created and destroyed by `preview.yml`, destroyed automatically after 8 hours, smaller settings and no reserved concurrency (cr-3-environments §2.1). Only CI plans and applies staging and prod (P3-2). **Consequences:** Per-env cost needs the `Environment` cost-allocation tag, which the payer admin activates (Q-28, COS-4). Staging, prod, the legacy stack (until switch-off) and Horilla share account quotas (Lambda concurrency, SES sending and suppression list) and blast radius (ARC-12, accepted by the owner, R-13).

### ADR-10 Repo layout [PROPOSED]
- **Context:** Code, schema and infra change together; the team is small. **Options:** Split repos ✗ two PRs per change.
- **Decision:** One repo (`app/`, `migrations/`, `infra/`, `tests/`, `.github/`); the front end stays separate. The system is built in a new repo (Sabeel-V2, CR-3 P3-6) with `milestone/*` and `docs/*` branches from `main`; the old repo, its `sabeel-v2` branch and the legacy-file removal (08 P2-46) do not apply. **Consequences:** One pipeline.

### ADR-11 Consistency [PROPOSED]
- **Context:** Stripe is charged before commit (STR-8); no idempotency or dedup (NFR-23, STR-6); no capacity locks (DM-10); mirrors drift (STR-2/4). **Options:** Stripe inside the transaction ✗ that is STR-8 · saga engine ✗ steps are idempotent.
- **Decision:** *Strong* (one transaction): seat capacity (`FOR UPDATE`), status-guarded updates, RBAC, sequence numbers (DM-7). *Money:* state + **outbox** row with a deterministic key → SQS → Stripe `Idempotency-Key`. *Webhooks:* `stripe_event` PK dedup → 200 → re-fetch (STR-18). *Eventual:* mirrors (daily reconciliation), emails, receipts; totals by query (DM-13). **Consequences:** Every money path is retry-safe.

### ADR-12 Migration and cutover [PROPOSED]
- **Context:** Thousands of rows (Q-7); the only client changes URL anyway (Q-21/22); keys rotate (Q-4); `dependants` migrates once (Q-9). **Options:** Phased ✗ dual writes · no data ✗ loses history.
- **Decision:** Big-bang, rehearsed twice on a prod copy inside the prod deployment: verified legacy backup (RDS snapshot, on-demand backups of all 15 DynamoDB tables, S3 copies; a test restore must match counts, 07 T-MIG-06) → freeze → ETL (RDS + 15 DynamoDB tables; mirrors rebuilt from Stripe) → register accounts by ID, enable the org destination, roll legacy keys (ADR-06 e) → re-point Amplify (the existing app in this account: `main` gets the new API URL and Cognito pool, 08 P2-25) → replay events → reconcile; Cognito migrate-user trigger. **Consequences:** No going back to the old system (08 P2-8 [OWNER-CONFIRMED]). The point of no return is enabling the org destination and rolling the legacy keys (ADR-06 e step 2–3); a gate that fails before it postpones the cutover, and after it every problem is fixed forward. The freeze lasts at most one day (08 P2-19). After cutover the legacy stack is switched off, except the legacy Cognito pool, which the migrate-user trigger reads until the bulk import. The verified backups are the archive (retention: 10-review OQ 3).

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
  if acct is None:
      if ignored.contains(n.context, n.livemode):     metric("ignored_account"); return 200   # no row, no alarm (08 P2-5)
      return reject(n, "unknown_account")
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
  - Membership comes only from app-created subscriptions on the `membership` account (with `sabeel_ref`). The WordPress membership form is retired at cutover; its existing subscriptions are linked to app users once during cutover, with an admin confirming each email match. Any later subscription without `sabeel_ref` raises a reconciliation finding and grants nothing (08 P2-2, resolves C-1).
- **Rejected events still get a 200.** A non-2xx response makes Stripe retry for 3 days and can auto-disable the destination (STR-3). An org destination is shared by every account, so one bad account would cut events for every account. Rejections are recorded, metered and alarmed instead.
- **Operations:**
  - **Health:** a `jobs` task reads the destination every 15 min (worker key, no context) and alarms if `status ≠ enabled` (MON-3).
  - **Alarms:** `rejected_unknown_account` > 0 (an account in the org that is neither registered nor on the ignore list; ops registers it, FR-15, or adds it to the ignore list, 08 P2-5), signature failures, DLQ depth (ADR-04).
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
- **Decision:** Secrets Manager in the shared account, one `sabeel/<env>/` path per environment (ADR-09, 08 P2-25):

| Secret | Value | Read by | Rotation |
|---|---|---|---|
| `sabeel/<env>/stripe/org-key-api` | `sk_org_…` (`api` permissions) | `api` role | Every 180 days, on staff change, or on suspicion: rotate in the org Dashboard with a 24 h grace → `PutSecretValue` → wait longer than the cache TTL → confirm the old key's request log shows zero use → expire it |
| `sabeel/<env>/stripe/org-key-worker` | `sk_org_…` (`worker` permissions) | `worker` and `jobs` roles | Same |
| `sabeel/<env>/turnstile-secret` (08 P2-14) | Cloudflare Turnstile secret key (guest donation bot check) | `api` role | On staff change or suspicion: rotate in the Cloudflare dashboard → `PutSecretValue` |
| `sabeel/<env>/stripe/event-destination-signing-secret` | `whsec_…` | `api` role | Every 180 days: "Roll secret" with up to 7 days of overlap (Stripe signs with both) → `PutSecretValue` |
| RDS-managed master secret (`rds!db-…`), both envs (CR-2, 01 A-6) | Master user password | `migrate` role (creates the roles, CR-6 §2.1) and break-glass role | RDS-managed, every 7 days |
| `sabeel/ci/stripe/org-key-api`, `…/org-key-worker`, `…/org-key-harness`, one set for CI, not tied to an environment (CR-2, 07 §5) | CI org-sandbox keys: the real `api` and `worker` shapes, plus a harness key with test-only rights (refunds, destination and account changes in the sandbox) | `ci-test` GitHub OIDC role | Every 180 days |

  - **Access:** each secret has a resource policy that denies `GetSecretValue` to every principal except its readers and a break-glass role. Secrets use the AWS-managed key, and CloudTrail logs every read (NFR-24).
  - **Provisioning:** Terraform creates only the empty secrets. Values are entered out-of-band, never in Terraform state or CI.
  - **Runtime:** Lambdas read secrets through Powertools Parameters with a 5-minute cache.
  - **Rotation is a runbook, not a rotation Lambda:** Stripe documents no API for creating or rotating org keys [UNKNOWN, OQ-11]. The first rotation is rehearsed in staging before go-live.
  - **No per-account Stripe secrets.** Publishable keys are data in Postgres (ADR-07), not secrets. CI uses its own org-sandbox key, read through GitHub OIDC (ADR-09).
- **Consequences:** Registering an account adds no secret. Cost at $0.40 per secret (Price List API 2026-11-14; the same in us-east-1, re-checked 2026-12-05), plus $0.05 per 10k reads: prod 5 secrets = $2.00/mo, staging 8 (incl. 3 CI keys) = $3.20/mo (CR-2, 08; the Turnstile secret is from 08 P2-14).

## Risks
- **R-1** SnapStart misses p99 → load test, ADR-01 fallbacks.
- **R-2** (Accepted by the owner, 08 P2-11) Prod + staging ≈ $169/mo at 1× incl. Amplify (08 §1, re-priced for REV-15, 08 P2-12, P2-14, P2-15 and P2-23: us-east-1, no second region; ≈ $159 with the Organization's free tiers) vs the $160 ceiling and $166.67/mo of credits; NAT ≈ 27 % of prod → budgets on the credit per account; the 08 §4 savings (NAT instance −$29, RDS RI −$14) stay available if the credits end.
- **R-3** The portal (other repo) must change token, URL, auth flow → cutover gated on it.
- **R-4** The account's Lambda concurrency quota is 10 [CONFIRMED 2026-12-05, `lambda GetAccountSettings`], shared today by 69 functions (REQ-1). Prod and staging reserve 56 each and AWS keeps 100 unreserved → raise it to 1,000 before the first staging deploy (08 P2-25). SES production access is already on (50,000/day). Credits need no action: they are shared across the Organization (08 P2-24). The dev account (CR-3) also has a quota of 10 [CONFIRMED 2026-12-05]: dev stacks reserve no concurrency, and an increase is requested before they run in parallel (cr-3-environments §2.4).
- **R-5** Discount config (FR-10) could reprice 229 live subs → golden tests vs `financial_service`, plus a read-only replay of every live tuition subscription before cutover (08 P2-49, 07 T-MIG-10).
- **R-6** The org destination is shared by every account; if Stripe disables it, every account loses events → always 200 after verification, 15-min health alarm, 30-day per-account backfill (ADR-13).
- **R-7** One org key reaches every account in the org, including the non-app accounts the owner keeps there (accepted, 08 P2-5) → ignore list, adapter calls only `active` registry rows, two restricted keys, no money movement on the `api` key, access policy (OQ-6), rotation runbook (ADR-06 f, ADR-14).
- **R-8** Rolling the legacy per-account keys at cutover breaks GiveWP if it shares those keys → the website team confirms GiveWP's Stripe connection before the first rehearsal (OQ-8, 08 P2-4); if it uses a pasted key, it gets a new restricted key on `donations` at cutover, outside the app. The WordPress membership form is retired at cutover (08 P2-2), so its key is rolled and not replaced.
- **R-9** Org keys, org destinations, org sandboxes and v1 thin events (GA 2026-09-30) are recent → prove the whole path in the staging org sandbox first; if org destinations fail there, use the ADR-13 fallback.
- **R-10** (Closed 2026-12-05, 08 P2-7: one school, so there is no cross-school isolation to protect; supersedes the 08 P2-6 acceptance.)
- **R-11** (Accepted by the owner, 08 P2-3) The legacy Stripe keys and webhook secrets stay readable through the public legacy routes, and the `samconfig.toml` DB password stays in the repo, until cutover → roll every legacy key and secret and change the legacy prod DB password at cutover (ADR-06 e step 3); before cutover, review each account's request logs and the org security history for unexpected use.
- **R-12** (Accepted by the owner, 08 P2-23) Everything runs in us-east-1 with no copy in a second region → a region outage stops the platform until AWS restores it, and a permanent loss of the region's data could not be recovered. Multi-AZ RDS, 14-day PITR and S3 versioning cover AZ loss, bad releases and corruption (01 §9).
- **R-13** (Accepted by the owner, 08 P2-25; ARC-12 stays open) Staging, prod, the legacy stack (until switch-off) and Horilla share one account → a wrong staging change, a leaked staging credential or a compromised legacy or Horilla role starts inside prod's account. Controls: per-env name prefixes and permissions boundaries (07 T-TF-07); the CMK key policy, the secret resource policies and the `private` bucket policy name only the env's own roles; the legacy stack is switched off after cutover. Developers keep their own admin roles (08 P2-27), so the boundaries limit CI, not people.
- **R-14** (Accepted by the owner, 08 P2-51) If org keys cannot carry an IP access policy (OQ-6), a stolen key works from anywhere → restricted keys with the minimum permissions (03 §3.2), the app's Stripe-call alarms (04 §2.4), Stripe-side alerts where Stripe offers them [UNKNOWN which], and a weekly review of Stripe API activity by an admin.

## Open Questions
- **OQ-1** (Resolved 2026-12-04, 08 P2-2: app only; WordPress membership form retired at cutover.) C-1: is membership sold in-app?
- **OQ-2** (Resolved 2026-12-05, 08 P2-19: DNS stays with its current provider, outside AWS (`route53 ListHostedZones` and `route53domains ListDomains` in the legacy account return 0 [CONFIRMED 2026-12-05]), and the records are added by hand from Terraform outputs; the portal may be down for up to a full day during cutover. Q-18's cause stays unknown (the owner suspects school-start registrations); the stage throttle and the peak load test cover a repeat, 02 C-14, 07 T-LOAD-02.) Q-18 cause; migration-window length; DNS host for `sabeelcenter.ca`.
- **OQ-3** (Resolved 2026-12-05, 08 P2-24: the credits are shared across the Organization, so they cover the new accounts, and they renew yearly. Rotation part resolved 2026-12-04, 08 P2-3: at cutover only; see R-11.) Do credits cover the new accounts (Q-27)? Rotate keys before cutover (Q-4)?
- **OQ-4** (Resolved 2026-12-05.) Q-19 is answered: prod plus one non-prod environment. Q-23's condition is met: the portal sends the phone only as the standard `phone_number` user attribute, never in `validationData` or `clientMetadata` [CONFIRMED, Sabeel-Platform origin/main `be62d041` (2026-11-13), `src/lib/auth/cognito.ts:117-128`], so PreSignUp reads only that attribute (01 §5, 07 T-FR-22). 08 lists Q-19 as open yet answers it; Q-23 was "keep all three until the portal is checked".
- **OQ-5** (Resolved 2026-12-04, 08 P2-1 [OWNER-CONFIRMED]: acceptable; ADR-06, ADR-07 and ADR-13 stand.) Owner: **confirm that organization API keys and the `Stripe-Context` header are acceptable under the no-Connect policy** (NFR-28). They create no connected accounts, use no OAuth and send no `Stripe-Account` header. However, Stripe documents `Stripe-Context` as superseding `Stripe-Account`. ADR-06, ADR-07 and ADR-13 depend on the answer.
- **OQ-6** (Resolved 2026-12-05, CR-3 P3-3 [OWNER-CONFIRMED]: access policies can be configured on the Stripe organization, and the owner configures them; the 08 P2-51 fallback (R-14) is not needed.) Can access policies (IP allowlist or ASN) be attached to org keys? The Stripe docs describe them only for account keys.
- **OQ-7** (Verification item, not an owner question: Stripe org sandbox, before phase 4.) Can an org key be limited to a subset of the org's accounts? The docs describe only per-resource restrictions.
- **OQ-8** (Decided 2026-12-05, 08 P2-4: GiveWP stays outside the app; the website team checks how it connects to Stripe before the first cutover rehearsal and, if it uses a pasted key, gets a new restricted key at cutover.) Which Stripe keys does GiveWP (`donations`) use? See R-8. Remaining action: the website team's finding. If GiveWP uses "Connect with Stripe" (OAuth), rolling the account's keys should not affect it, and that connection belongs to GiveWP, not to the app (NFR-28 governs the app) [INFERRED from how OAuth access differs from account keys; confirm in the check]. (The WordPress membership form on `programs` is retired at cutover, 08 P2-2.)
- **OQ-9** (Resolved 2026-12-05, 08 P2-7: one school, none planned; multi-school support dropped from ADR-07.) How many schools are planned? Must school staff be isolated from other schools' data (this decides RLS, R-10)? Can a parent or student belong to two schools?
- **OQ-10** (Resolved 2026-12-05, 08 P2-5: yes; they stay in the org on an ignore list; more app accounts may be added later through FR-15.) Does the Stripe org contain accounts the app must never touch? Their events would raise unknown-account alarms (ADR-13).
- **OQ-11** (Verification item, not an owner question: Stripe org sandbox, before phase 4.) Does Stripe offer an API to create or rotate org keys, which would allow a Secrets Manager rotation Lambda (ADR-14)?

## Canonical names (binding, CR-2 2026-11-15)

Every doc uses these names. A new queue, topic, schedule, secret or Stripe-facing route is added here first. Staging and prod share one AWS account (08 P2-25), so every AWS resource name is prefixed `sabeel-<env>-` and every secret `sabeel/<env>/`; the table gives the part after the prefix (e.g. `sabeel-prod-stripe-events.fifo`, `sabeel-staging-ops-critical`).

| Kind | Name | Purpose | Owner doc |
|---|---|---|---|
| SQS FIFO + FIFO DLQ | `stripe-events.fifo` | Event ids; group = `{account_ref}:{related_object_id}`, dedup = `evt_` id | 03 §6 |
| SQS FIFO + FIFO DLQ | `outbox.fifo` | Outbox row ids (`stripe_call` and `domain` ops, incl. `placement`, `account_verify`); group = `outbox.group_key` | 03 §8, 05 |
| SQS standard + DLQ | `notifications` | `notification` row ids (every email) | 04 §1 |
| SQS standard + DLQ | `ses-events` | SES bounce, complaint, reject events from SNS `ses-events` | 04 N-7 |
| SQS standard + DLQ | `ops-alerts` | Alarm messages from SNS `ops-critical` and `ops-warning` → `ops_alert` rows for the portal's notifications dropdown (08 P2-12) | 04 O-9 |
| SQS standard | `scheduler-dlq` | Undelivered Scheduler invocations | 01 §4 |
| SNS | `ops-critical`, `ops-warning` | Sev1 and Sev2 alarms, Budgets, RDS events. Both → SQS `ops-alerts`; `ops-critical` also emails one shared admin address (08 P2-12) | 04 §2.4, O-9 |
| SNS | `ses-events` | SES event adapter → SQS `ses-events` | 04 N-7 |
| Schedule (`jobs`) | `outbox-sweeper` every 5 min | Re-enqueue `pending` outbox, `received` stripe_event and `queued` notification rows older than 2 min; emits the outbox gauges | 01 A-2 |
| Schedule | `synthetic-check` every 5 min | `GET /v1/health` on the public domain | 04 O-6 |
| Schedule | `destination-health` every 15 min | Read the org event destination | ADR-13 |
| Schedule | `reconciliation` daily 03:30 | 03 §9, per active account | 03 §9 |
| Schedule | `housekeeping` daily 04:30 | Retention purges (05 §7), poll open/close (legacy PollScheduler), saved cards expiring within 90 days (03 F-04) | 05 §7 |
| Schedule | `scheduled-donations` daily 06:00 | Due donation schedule items → outbox | 03 U-3 |
| Schedule | `tuition-scanner` daily 07:00 | Due `scheduled` subscriptions and term-end cancellations → outbox | 03 U-8 |
| Secrets | ADR-14 table | 3 Stripe secrets + 1 Turnstile secret per env (08 P2-14), RDS master, 3 CI keys (staging) | ADR-14 |
| Routes | `POST /v1/stripe/events`; `/v1/checkout-sessions[/{id}]`; `/v1/public/checkout-sessions[/{id}]` (guest one-time donations, 08 P2-14); `/v1/setup-intents`; `/v1/student-applications/{id}/setup-intents`; `/v1/book-fees/{id}/checkout-sessions`; `/v1/billing-portal-sessions`; `/v1/payment-methods`; `/v1/admin/stripe-accounts[/{id}[/verify\|/probe\|/confirm-probe\|/deactivate\|/reconcile]]`; `/v1/admin/ignored-stripe-accounts[/{id}]` (08 P2-5); `/v1/admin/stripe-events`; `/v1/operations/{id}` | Every Stripe-facing route; the id returned by a checkout or setup route is the `payment_attempt` id, and its `GET` is the status poll | 02 §3.1 |

## Requests to other docs
All items below were resolved on 2026-11-15 (CR-2); the outcome per item is in [10-review-log.md](10-review-log.md). Items for docs that do not exist yet (Security, Migration, front end) are carried in the hand-off register of [10-review-log.md](10-review-log.md) §3; [09-plan.md](09-plan.md) is the combined plan.
- **Architecture/Data model:** inventory + diagram; RBAC, `outbox`, `stripe_event`, discounts (FR-10), DynamoDB map, FK indexes (DM-18).
- **API/Stripe:** access tokens, `Idempotency-Key`, server-side prices (STR-11, API-6, API-8), drop Q-15 routes; dunning (STR-16), refunds (STR-21), DM-5, STR-22.
- **Security/Ops/Cost/Migration:** close ARC-1, API-2–9, STR-12; alarms (MON-1, MON-3, MON-4, MON-5, MON-6), NFR-24; verify the monthly cost (now 08: $169.16 at 1×); ETL runbook.

From CR-1 (ADR-06, ADR-07, ADR-13, ADR-14), each downstream doc must cover:

| Doc | Must cover |
|---|---|
| Data model | `stripe_account` with the ADR-07 (b) constraints (one active per purpose) and `stripe_account_ignored`; `stripe_account_ref` on every Stripe-linked row, outbox included; `stripe_event` (+ `stripe_account_ref`, `livemode`, `status` incl. `rejected_*` / `ignored`); customer mapping keyed by `(stripe_account_ref, app_user)`; RBAC assignment scope; drop `PaymentAccount` |
| API | Drop `/v1/payment-account*` and `/v1/webhook/*`. Add `POST /v1/stripe/events` and `/v1/admin/stripe-accounts` (register, verify status, deactivate; FR-15). Responses that return a `client_secret` also return `publishable_key`. No request body or path carries an account |
| Stripe | Per-key permission matrix proven in the CI org sandbox (403-driven); final `enabled_events` with one handler each; handling of GiveWP and WordPress objects; the `GET /v1/account` verification rules; runbooks for onboarding, deactivation and the legacy-key roll at cutover |
| Security | Secret resource policies; Stripe access policies (OQ-6); org-key compromise runbook; org Dashboard roles and 2FA; deny-by-default RBAC (ADR-07 layer 2, ADR-08); privacy notice for the Turnstile check on the guest donation page (08 P2-14) |
| Ops/Monitoring | Alarms for destination status, rejected events by reason, signature failures and DLQ depth; Stripe metrics per key × account; monthly review of the org security history; every alarm shown in the portal's notifications dropdown for all admins, Sev1 also by email (04 O-9, 08 P2-12) |
| Testing | Recording transport asserting `Stripe-Version` and `Stripe-Context` on every call; account-isolation suite (ADR-07 layer 6); thin-event handler contract tests with `stripe listen` / `stripe trigger` |
| Cost | Secrets Manager: 5 secrets in prod ($2.00/mo) and 8 in staging ($3.20/mo) (ADR-14; Turnstile, 08 P2-14) |
| Migration | ADR-06 (e) migration steps inside the ADR-12 runbook; the website team's GiveWP connection check (OQ-8, 08 P2-4) done before the first rehearsal |
| Front end (other repo, R-3) | Read `publishable_key` from session and intent responses instead of calling `/v1/payment-account/{accountName}/public-key`. Show `GET /v1/admin/alerts` in the notifications dropdown for users with `ops_alerts.read`, polling every 60 s (08 P2-12). Guest one-time donations: the Turnstile widget, `POST /v1/public/checkout-sessions`, and a sign-in prompt for monthly gifts (08 P2-14) |

## Decisions summary

| # | Decision | Choice | Key reason | Requirements addressed |
|---|---|---|---|---|
| 1 | Compute | Lambda only (python3.14, arm64, one zip): api/worker/jobs/migrate in VPC, auth-triggers outside; prod api 1 GB + SnapStart (≈ $9/mo, 2 retained versions); HTTP API with route throttles; NAT GW in prod ($36.50/mo incl. IPv4), t4g.nano NAT instance in staging (≈ $7/mo) | One platform with managed SQS/Scheduler, patched runtime, scale-to-zero; Fargate (≈ $31/mo prod) is the p99 fallback | NFR-2/4/5/7/25/26, REQ-1/2, ARC-4, ARC-9, ARC-10, ARC-16, ARC-21, COS-2, STR-7 |
| 2 | Framework/runtime | Python 3.14, FastAPI, Pydantic v2, SQLAlchemy 2 (sync) + psycopg 3, Alembic (fresh baseline), Mangum, Powertools (no `log_event`, PII redaction), uv | One stack and SDK pin; SnapStart-safe adapter; Lambda Web Functions are Node.js-only | ARC-8, ARC-18, STR-5, STR-23, DM-27, API-17, NFR-5, NFR-21 |
| 3 | Docker | Local dev (compose: Postgres 18, Stripe CLI) + CI (Testcontainers; zip built in the Lambda arm64 image) only; zip artifacts | AWS-patched runtime; no registry | Automated-testing constraint, ARC-18 |
| 4 | Async | SQS (+DLQ) for work: FIFO `stripe-events.fifo` and `outbox.fifo`, standard `notifications`, `ses-events` and `ops-alerts`; EventBridge Scheduler (`America/Halifax`) for time; SNS for alarms (Sev1 email + portal dropdown, 08 P2-12) and the SES event adapter; no bus or Step Functions yet | One rule per tool; DLQ everywhere; per-object order for money | ARC-6, ARC-20, STR-9, STR-10, MON-1, MON-4, NFR-19 |
| 5 | Datastore | RDS PostgreSQL 18: prod t4g.small Multi-AZ ($47/mo), staging t4g.micro ($12/mo), 14-day PITR, IAM DB auth, data CMK, backups in us-east-1 only (08 P2-23); no Proxy; no DynamoDB; S3 `private` (aid documents, receipts, versioned, presigned) + `public-media` per env | Tiny relational data; failover without on-call | NFR-10/13/14/26, ARC-3, ARC-4, ARC-5, ARC-14, DM-8, DM-15–21, DM-26, DM-28 |
| 6 | Stripe access | Keep the three accounts (donations, membership, school) in the Sabeel org, no Connect. Two restricted org keys per env (`api`: sessions and customers, no money movement; `worker`: money movement via outbox). One adapter sets `Stripe-Context` (registry refs only) and `Stripe-Version: 2026-10-28.endive` on every call. Publishable key returned with each `client_secret`. Org sandboxes for staging and CI. Legacy per-account keys rolled at cutover, never stored again | CR-1: no per-account secrets; one key set serves every school; least privilege limits the org-wide blast radius | FR-6/9, FR-15, NFR-18, NFR-27, NFR-28, NFR-29, ARC-1, ARC-17, STR-1, STR-5, STR-11, STR-13, STR-23, STR-31, API-1, DM-1, C-1 |
| 7 | Tenancy | One school, no tenant column (08 P2-7); `stripe_account` registry (≤ 1 active account per purpose); 6 account isolation layers (server-chosen account, registry refs only, stored account ref, event lookup by account, CI suite); no RLS | Owner: one school; no flow may act on another purpose's account (CR-1) | FR-15, NFR-30, STR-11, STR-20 |
| 8 | Auth | Cognito per env (Terraform, Essentials, TOTP for staff), access tokens, Postgres RBAC (code-defined permissions, admin-built roles), `sub` as identity; guests make one-time donations only, through `/v1/public/checkout-sessions` with a Turnstile check (08 P2-14) | Admin-built roles; immediate revocation | FR-11/12/14, API-2, API-3, API-4, API-5, API-7, API-9, ARC-2, ARC-13, ARC-15, STR-12, DM-4, DM-9, DM-35, C-2 |
| 9 | Envs/accounts/CI | staging + prod as two deployments in the existing (legacy) AWS account, an Organization member (Q-28, 08 P2-25), us-east-1 (08 P2-23), changed only by CI; on-demand per-developer dev stacks in a separate dev account (CR-3); `sabeel-<env>-` names and per-env IAM boundaries; one Terraform S3 state bucket with `use_lockfile` and `prevent_destroy`, GitHub Actions + OIDC, one artifact promoted, one AWS Budget per environment (tag-filtered) | Owner decisions; per-env cost via tags | NFR-22, NFR-25, ARC-11, ARC-12 (accepted, R-13), COS-1, COS-3, COS-4, COS-5, MON-2, STR-29, D-1–D-11 |
| 10 | Repo | Single repo: app + infra + migrations + tests | One PR per change | Drift (D-*), automated testing |
| 11 | Consistency | Postgres transactions + `FOR UPDATE`/status guards; outbox + deterministic Stripe idempotency keys (stored Stripe id checked after 24 h); `stripe_event` dedup + re-fetch; client `Idempotency-Key`; `version` column; daily reconciliation; jobs unique per (job, date) | Money never moves inside a transaction | NFR-12, NFR-23, STR-2, STR-6, STR-8, STR-9, STR-10, STR-18, STR-22, DM-2, DM-3, DM-6, DM-7, DM-10, DM-11, DM-13, DM-14, API-10, API-11 |
| 12 | Migration/cutover | Big-bang, rehearsed twice (PII stays in the prod deployment); ETL all data, receipts keep numbers, mirrors rebuilt from Stripe; lazy Cognito migration then bulk import; Stripe event replay; verified legacy backup first; no rollback, fix-forward only; legacy stack off after cutover except the Cognito pool (08 P2-8) | Tiny data; the one client must switch anyway | NFR-3, NFR-15, NFR-17, NFR-18, Q-2, Q-4, Q-6–Q-9, Q-21, Q-22 |
| 13 | Stripe events | One org-level thin webhook destination per env (`@organization_members`), 22 enabled `v1.*` types (03 §10); `context` checked against the registry; unknown, pending or deactivated → 200, recorded, alarmed; destination health checked every 15 min; fallback = per-account destinations created by the worker | One secret and route for every account; onboarding needs no Stripe configuration | FR-8, FR-16, NFR-28, ARC-7, MON-3, STR-3, STR-4, STR-5, STR-7, STR-15, STR-16, STR-17, STR-21, STR-26, STR-28, STR-29 |
| 14 | Secrets | Secrets Manager: 2 org keys + 1 signing secret + 1 Turnstile secret (08 P2-14) per env, plus the RDS-managed master secret and 3 CI sandbox keys; resource policies scoped to the reader roles; values set out-of-band; rotation runbook (180 days, on staff change or suspicion) | Least privilege; no secret per account | NFR-18, NFR-29, ARC-1, ARC-17, STR-1, STR-13, STR-26 |

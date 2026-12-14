# Phase 3 backlog

Source: [09-plan.md](../proposed/09-plan.md) §12 build order, refined with 00, 01 §10, 06, 07. Test IDs are from
[07-testing.md](../proposed/07-testing.md) §4; failure rows F-nn are from [03-stripe.md](../proposed/03-stripe.md) §13
(F-nn is tested by T-STR-nn). Requirements are in [docs/current/07-requirements.md](../current/07-requirements.md).
Status lives in [progress.md](progress.md). The design is binding (see [CLAUDE.md](../../CLAUDE.md)): a task that
cannot follow it stops and raises a change request.

**Conventions**

- Each task is sized for one sitting (one focused session, about half a day of work) and ends in one or a few commits.
- "Done" for a task = its tests pass, lint and type checks pass, and the 07 §5 coverage targets for the touched
  packages are met. A milestone is done when every task is done, its acceptance criteria hold, the whole suite is
  green, and `progress.md` is updated with a summary.
- Model: **opus** for payments, concurrency, migrations and security; **sonnet** otherwise. A task marked *(opus)*
  inside a sonnet milestone overrides the milestone default.
- Infrastructure grows with the code: each milestone adds the Terraform modules it needs (01 §10), each with its own
  `terraform test` plan tests (T-TF-01, T-TF-02).
- Where a test ID runs at two levels (I + Sys-L), the integration level is part of the milestone that owns the ID.
  The sandbox level runs as soon as the CI org sandbox exists (M7), and in full in M17.

## Milestone overview

| ID | Milestone | 09 phase | Depends on | Model |
|---|---|---|---|---|
| M0 | Scaffold, tooling & CI | 0–1 | – | sonnet |
| M1 | Terraform foundation | 1 | M0 | sonnet (IAM tasks opus) |
| M2 | Data layer & migrations | 2 | M0, M1 | opus |
| M3 | API skeleton, auth & RBAC | 3 | M2 | opus |
| M4 | Async backbone: outbox, queues, worker, jobs | 3–4 | M2, M3 | opus |
| M5 | School setup, catalogue & community content | 3 | M3, M4 | sonnet |
| M6 | Enrolment, aid & family records | 3 | M4, M5 | opus |
| M7 | Stripe gateway, secrets & account registry | 4 | M4 | opus |
| M8 | Stripe event ingestion & reconciliation | 4 | M7 | opus |
| M9 | Payments I: Checkout & SetupIntent paths | 4 | M6, M8 | opus |
| M10 | Payments II: off-session charges, subscriptions & scheduled jobs | 4 | M9 | opus |
| M11 | Payments III: receipts, refunds, disputes & failure-matrix completion | 4 | M10 | opus |
| M12 | Phase-4 exit documents: Security, Migration, Ops runbooks | 4 (exit gate) | M7–M11 (in parallel) | opus |
| M13 | Notifications (SES, templates en/ar) | 5 | M4, M6, M9 | sonnet |
| M14 | Observability, alerts & audit | 5 | M4, M13 | sonnet |
| M15 | Retention & privacy jobs | 5 | M6, M11, M14 | opus |
| M16 | Delivery pipeline & deployed environments | 5–6 | M1–M15 | sonnet (IAM tasks opus) |
| M17 | System, load & security test campaign | 6 | M16 | opus |
| M18 | Data migration & cutover | 6 | M17, M12 | opus |

The phase-4 exit gate of 09 §12 (T-STR, T-PERM, and the Security, Migration and runbook docs approved, 08 P2-50)
is met when M7–M12 are all done.

---

## M0 – Scaffold, tooling & CI

**Goal.** An empty but complete project skeleton that matches 06 §1, with every static gate and the PR pipeline
running, so that each later task only adds code and tests.

**Depends on.** Nothing. **Model.** sonnet.

| # | Task |
|---|---|
| M0.1 | `pyproject.toml` (uv groups `runtime`/`dev`/`test`), `.python-version` 3.14, `uv.lock`; ruff (06 §5 rules incl. `banned-api` for `stripe`, `datetime.now`, `print`), mypy strict, pytest + coverage config, `Makefile`, `.env.example` (names only) |
| M0.2 | Package tree of 06 §1 with empty layers; import-linter contracts of 06 §2.1; architecture tests T-ARC-01 and T-ARC-03 (no `async def` in `app/`, `auth_triggers` imports only boto3 + stdlib, import-time budget placeholder) |
| M0.3 | `app/settings.py`: frozen pydantic-settings, `ENVIRONMENT` rules, env-value guard for `sk_`/`rk_`/`whsec_` and password-auth refusal in staging/prod (T-ARC-04); `app/observability` skeleton (logger with redaction formatter stub, metrics allow-list enum stub, correlation context) |
| M0.4 | `tests/` layout of 07 §2: `conftest.py` markers (unit, integration, contract, system, load) and a `tid` marker for Test IDs, `factories/`, `fakes/` (FrozenClock, InMemoryQueue, FakeMailer stubs), `oracles/` package; Testcontainers Postgres 18 session fixture with template databases |
| M0.5 | `.pre-commit-config.yaml` (ruff, mypy, import-linter, gitleaks, `terraform fmt`, `uv lock --check`), `docker-compose.yml` (postgres:18; `stripe-cli` and `aws` profiles stubbed), `docker/dev.Dockerfile`, `docker/lambda-build.Dockerfile` + `scripts/build_zip.sh` (arm64 zip + sha256) |
| M0.6 | `.github/workflows/pr.yml` stage 1 (static) + stage 2 (unit/integration) + zip build; `CODEOWNERS`, `dependabot.yml`. Verify Python 3.14 wheels on arm64 and test tools (06 B-R4, 07 T-R4) and the arm64 runner (06 OQ-B5); record findings |
| M0.7 | Phase-0 prerequisites list (human actions, tracked here, not code; CR-3 §8): Lambda quota raise in the legacy account to 1,000 before the first staging deploy (00 R-4) and in the dev account before parallel dev stacks; access policies on the Stripe org keys (owner, P3-3); bootstrap of the legacy account by the owner (after M1.1); cost-allocation tags (payer admin); CI and staging Stripe org sandboxes (07 §5); a personal Stripe org sandbox per developer; while the repo is public: Actions approval for outside contributors and the `production` environment with required reviewers (CR-3 §8); block the legacy payment-account routes and roll the live Stripe keys (CR-3 §8, risk of the public `docs/current/`) |

**FR/NFR.** Groundwork for all; NFR-18/NFR-29 guard (T-ARC-04).
**Test IDs.** T-ARC-01, T-ARC-03, T-ARC-04.
**Acceptance.** `make lint test build` passes locally and in `pr.yml`; gitleaks clean; the zip builds for arm64;
import-linter contracts are active and fail on a deliberate violation; B-R4 findings recorded in `progress.md`.

---

## M1 – Terraform foundation

**Goal.** Account bootstrap and the shared, data-free infrastructure of 01 §10, with module tests, lint and policy
scans in CI. The modules are applied first as a dev stack in the dev account (CR-3 §2.1); staging and prod get only
plans until M16.

**Depends on.** M0. G-1 is resolved by [CR-3](../proposed/cr-3-environments.md): dev root `infra/envs/dev/`, one
stack per developer. The dev account is kept (G-14) and was cleaned on 2026-12-05 (G-16).
**Model.** sonnet; M1.1 and M1.6 opus (IAM, security boundaries).

| # | Task |
|---|---|
| M1.1 *(opus)* | `global/bootstrap`: state bucket (`use_lockfile`, versioning, TLS-only, BPA, `prevent_destroy`), GitHub OIDC provider, `ci-plan` and `ci-apply-<env>` roles with per-env permissions boundaries, account BPA, EBS default encryption, Access Analyzer. With `environment = "dev"` it creates the `ci-dev` role limited to `sabeel-dev-*` and `sabeel-tftest-*` (CR-3 §2.3). Applied in the dev account here; the owner applies it in the legacy account |
| M1.2 | `modules/network` (2 AZs, public/private/isolated, NAT gateway or instance by variable, `nat_az`, S3 gateway endpoint, REJECT flow logs, NACLs) + unit tests |
| M1.3 | `modules/kms_key` (single-Region CMK, rotation, key policy from role ARNs) and `modules/bucket` (BPA, TLS-only, encryption, versioning, lifecycle), each with the `protect` flag for `prevent_destroy` (01 §10, CR-3) + unit tests |
| M1.4 | `modules/secrets` (empty secrets + reader resource policies, ADR-14 table) + unit tests; no values in state |
| M1.5 | `modules/observability` part 1: SNS `ops-critical`/`ops-warning`, AWS Budget per environment with 80 %/100 % alerts (T-NFR-11); `modules/audit`: CloudTrail trail, log-file validation, S3 data events, audit bucket |
| M1.6 *(opus)* | Env root modules `envs/dev` (variable `name`, state key `envs/dev/<name>/terraform.tfstate`, dev sizes of CR-3 §2.1), `envs/staging`, `envs/prod` with `default_tags`, `environment` validation (`dev`, `staging`, `prod`) and `expect_failures` tests (T-TF-02); T-TF-07 boundary checks with `iam simulate-principal-policy`; T-NFR-10 region check from `terraform show -json` |
| M1.7 | `.tflint.hcl`, `.checkov.yaml` (only the 01 §10 allowed skips), CI stage 3 (fmt, validate, tflint, checkov, `terraform test`, plans for staging and prod posted to the PR) (T-TF-04); first dev stack applied from `infra/envs/dev` and destroyed again |

**FR/NFR.** NFR-22 (us-east-1 only), NFR-24 (CloudTrail), NFR-25 (budgets); ARC-12 boundaries.
**Test IDs.** T-TF-01 (modules of this milestone), T-TF-02, T-TF-04, T-TF-07, T-NFR-10, T-NFR-11.
**Acceptance.** Clean `plan` for every env root (09 phase 1 exit gate); a dev stack applies and destroys cleanly from `infra/envs/dev`;
tflint and checkov report 0 findings; every module has at least one `*_unit_test.tftest.hcl`.

---

## M2 – Data layer & migrations

**Goal.** The full PostgreSQL schema of 05 (DBML is the source), the Unit of Work and transaction rules of 06 §2.2,
roles and grants, and the RDS instance in dev.

**Depends on.** M0, M1. **Model.** opus (migrations, concurrency).

| # | Task |
|---|---|
| M2.1 | `db/engine.py` (IAM token per connect, `pool_pre_ping`, pool size 1/no overflow/`pool_timeout`≈1 s, `verify-full` TLS, password auth only in local/ci); `db/session.py`; `db/uow.py` with the `WriteInTransaction` context flag and one serialization retry (T-ARC-05 part, T-ARC-06) |
| M2.2 | ORM models part 1: identity, RBAC, catalogue, school setup tables from the DBML (enums, minor-unit money, `uuid7` ids, `version` columns) |
| M2.3 | ORM models part 2: enrolment, aid, attendance, membership, donations, content tables |
| M2.4 | ORM models part 3: Stripe-linked tables (`stripe_account`, `stripe_account_ignored`, customers, attempts, subscriptions, refunds, disputes, receipts, `stripe_event`), `outbox`, `idempotency_key`, `notification`, `email_suppression`, `job_run`, `audit_event`, `ops_alert`; composite same-account FKs (05 §3) |
| M2.5 | Alembic fresh baseline, `alembic check` gate (T-MIG-01); oracle `oracles/constraints.py` parsed from the DBML; T-MIG-02 (composite FKs, partial uniques, CHECKs), T-MIG-03 (FK indexes); T-MIG-02 also compares the migrated tables with the DBML (60 tables, CR-3) |
| M2.6 | Postgres roles `app_api`, `app_worker`, `app_jobs`, `app_migrator` and grants (05 §7); `audit_event` INSERT/SELECT only (T-MIG-04, T-NFR-06); T-TEN-04 and T-TEN-08 constraint tests; T-SM-04 status-guarded updates under concurrent writers |
| M2.7 | `modules/database` (RDS PG 18, Multi-AZ by variable, 14-day PITR, IAM auth, CMK, managed master secret, `prevent_destroy`) + unit tests; `migrate` entrypoint (returns the revision); T-MIG-05 expand-then-contract harness (previous-release schema + seed, then upgrade) |

**FR/NFR.** NFR-12 (consistency), NFR-13 (PITR), NFR-14, NFR-24 (audit table), NFR-30 (layer 4 FKs).
**Test IDs.** T-MIG-01, T-MIG-02, T-MIG-03, T-MIG-04, T-MIG-05, T-TEN-04, T-TEN-08, T-SM-04, T-NFR-06, T-ARC-05, T-ARC-06.
**Acceptance.** `alembic upgrade head` from empty as `app_migrator` gives one head and no model diff; every DBML
constraint exists; no runtime role can run DDL; RDS in dev reachable only from the private subnets; 09 phase 2
exit gate T-MIG-01–05 green.

---

## M3 – API skeleton, auth & RBAC

**Goal.** The HTTP transport of 02 §1–§2 and 06 §2.6–§2.7: problem+json errors, cursors, idempotency, ETags,
deny-by-default RBAC with program-type scopes, JIT users from Cognito `sub`, the PreSignUp trigger, and the API
deployed in dev behind an HTTP API with a JWT authorizer.

**Depends on.** M2. **Model.** opus (auth, idempotency, concurrency).

| # | Task |
|---|---|
| M3.1 | `create_app()`, `RequestContext` and `BodyLimit` ASGI middlewares, redacting log formatter, `errors.py` problem table (T-API-03), `GET /v1/health` |
| M3.2 | `deps.py`: claims → Principal from the API Gateway scope, `ApiGatewayScope` test wrapper; `guard()`/`require()` with `x-permission`; route walk T-API-07; Lambda handler with real HTTP API v2 events (T-API-08) |
| M3.3 | `app_user` JIT creation from `sub` and the `email` claim, linking migrated rows (CR-7 §2.1), and `/v1/me` read/patch (T-FR-01); migration `0002` seeds the default roles (CR-7 §2.2); RBAC services: roles from code-defined permissions, `rbac.manage`, program-type scope, grant union (T-FR-20, T-AUZ-04) |
| M3.4 | Permission oracle parsed from 02 §2; generated authorization matrix T-AUZ-01; ownership 404 T-AUZ-02; scope/permission T-AUZ-03; T-TEN-01 (no account field in `openapi.json`) |
| M3.5 | `services/_idempotent.py` (single-transaction commands; `in_flight` variant left for M9), T-API-04 (non-Stripe cases), T-CON-02; ETag/`If-Match` T-API-06, T-CON-11; cursor codec T-API-05 (incl. Hypothesis) |
| M3.6 | `openapi.json` export + diff, `oasdiff` gate (T-API-02); Schemathesis in-process (T-API-01); log canary test T-NFR-07 |
| M3.7 | `auth_triggers` PreSignUp (`phone_number` attribute only, one `ListUsers` with `Limit 1`, T-FR-22) and Pre Token Generation `V2_0` (verified `email` claim, CR-7); Terraform `modules/identity`, `modules/lambda_function`, `modules/http_api` (JWT authorizer, throttles, access logs) + unit tests; deploy `api` to dev |
| M3.8 | `scripts/seed_local.py --dsn` with synthetic data from the factories for the M2 – M3 tables (CR-6 §2.4); later milestones add their tables' seed data |
| M3.9 *(opus)* | `migrate` function deployed to dev with the RDS role setup of CR-6 §2.1: master secret read, `cluster_sql` (`rds_iam`, SET on `app_owner`), `database_sql`, then `alembic upgrade head` as `app_migrator`; `GetSecretValue` on that one secret; check whether the managed secret takes a resource policy; the first-Admin `bootstrap_admin_email` (CR-7 §2.2) |

**FR/NFR.** FR-1, FR-11, FR-12, FR-14; NFR-20, NFR-21 (redaction), NFR-23 (client idempotency), NFR-29 (no account in API).
**Test IDs.** T-FR-01, T-FR-20, T-FR-22, T-API-01, T-API-02, T-API-03, T-API-04 (non-Stripe), T-API-05, T-API-06,
T-API-07, T-API-08, T-AUZ-01, T-AUZ-02, T-AUZ-03, T-AUZ-04, T-TEN-01, T-CON-02, T-CON-11, T-NFR-07.
**Acceptance.** Every route is either guarded or in `PUBLIC_ROUTES`; the generated matrix matches 02 §2 for all 7
roles; revocation applies on the next request; replays return the stored body; no canary PII in logs; `api` answers
`/v1/health` in dev through the HTTP API.

---

## M4 – Async backbone: outbox, queues, worker, jobs

**Goal.** The transactional outbox, the after-commit publisher, the sweeper, the SQS worker router, the job
registry with `job_run` claims, and the notification row writer, all retry-safe (ADR-04, ADR-11, 06 §2.3).

**Depends on.** M2, M3. **Model.** opus (concurrency, exactly-once).

| # | Task |
|---|---|
| M4.1 | `domain/payments/ops.py`: `Op` enum, key builder `sbl:{env}:{op}:{id}:{gen}`, dedupe-key builder; outbox status machine; T-SM-06 (outbox, `stripe_event`, notification statuses) |
| M4.2 | `uow.outbox.add` + after-commit publish hook; T-OBX-01 (commit or roll back together), T-OBX-02 (dedupe), T-OBX-05 (`domain` effect atomic with `done`) |
| M4.3 | `outbox_dispatch` claim → call → settle with a handler registry and a fake op; `RetryableError`/`PermanentError`; T-OBX-03 crash points; T-OBX-07 Hypothesis stateful model; T-CON-07 |
| M4.4 | `workers/sqs_router.py` with the Powertools batch processor (FIFO `skip_group_on_error`, partial failures); `adapters/aws/sqs.py`; `adapters/local` DB-polling queue for dev |
| M4.5 | `jobs` entrypoint, job registry, `job_run (job, run_date)` claim, `JobCompleted`; `outbox-sweeper` (pending outbox, received events, queued notifications > 2 min); T-FR-25, T-CON-08, T-NFR-01, T-REC-04 |
| M4.6 | Notification row writer used by business transactions (dedupe key, locale field, `NOTIFICATIONS_MODE` off/log) with `FakeMailer`; full sending comes in M13 |
| M4.7 | Terraform `modules/queue` (queue + DLQ + redrive `maxReceiveCount` 5, visibility 6× timeout, TLS policy, DLQ alarm) and `modules/scheduler` (group, schedules in `America/Halifax`, role, `scheduler-dlq`) + unit tests; nightly apply tests T-TF-05 (dev account, `ci-dev` role, CR-3 §2.5); T-ARC-02 (`Op` ↔ handler ↔ key builders) |
| M4.8 | `operation` view (migration) with the status map of CR-6 §2.5; `GET /v1/operations/{id}` builds `resource_url` from an aggregate-type map, with a unit test that every type has an entry |

**FR/NFR.** FR-8 (jobs, placement plumbing); NFR-8 (send failure recovery), NFR-12, NFR-23.
**Test IDs.** T-OBX-01, T-OBX-02, T-OBX-03, T-OBX-05, T-OBX-07, T-SM-06, T-CON-07, T-CON-08, T-FR-25, T-NFR-01, T-REC-04, T-ARC-02, T-TF-05.
**Acceptance.** Every crash point in T-OBX-03 converges to exactly one effect; a lost `SendMessage` is repaired by
the sweeper within 5 min; a second job invocation for the same date is a no-op; queues and schedules exist in dev.

---

## M5 – School setup, catalogue & community content

**Goal.** The non-payment CRUD surface: school setup (02 §3.3), teachers, org catalogue (02 §3.7 non-Stripe parts),
school recipient lists, uploads, and the below-the-line content (02 §3.8).

**Depends on.** M3, M4. **Model.** sonnet.

| # | Task |
|---|---|
| M5.1 | Programs, terms, schedules, classrooms (CRUD, delete refused when referenced); the program `stripe_sync` field and outbox op are stubbed until M10 (T-FR-07 CRUD part) |
| M5.2 | Teacher assignment and teacher-scoped reads of own classrooms, classes and attendance (T-FR-08) |
| M5.3 | Org products, categories (incl. banner change by id), partners; one active membership product; public GETs without stats or account (T-FR-16) |
| M5.4 | `/v1/school/settings` recipient lists CRUD (T-FR-21 CRUD part; mail routing in M13) |
| M5.5 | Uploads: `adapters/aws/s3.py`, presigned PUT/GET, server-chosen key prefix, size/type limits, `public-media` copy from `uploads/` to `media/` (T-API-10); Terraform buckets `private` and `public-media` |
| M5.6 | Announcements, references, polls (vote once, member-only), Ramadan public GET, `content.manage` (T-FR-28) |

**FR/NFR.** FR-4, FR-7, FR-12, FR-13; below-the-line content.
**Test IDs.** T-FR-07 (CRUD part), T-FR-08, T-FR-16, T-FR-21 (CRUD part), T-FR-28, T-API-10.
**Acceptance.** All routes of 02 §3.3 and §3.8 and the non-Stripe routes of §3.7 exist, are in the spec with
`x-permission`, and pass T-AUZ-01 and T-API-01; uploads never accept a client-sent key.

---

## M6 – Enrolment, aid & family records

**Goal.** Parent-owned records and the school workflows of 02 §3.4–§3.6 without Stripe calls: children with
consent rules, applications, aid, waitlist, enrolments, attendance, cancellation requests, discounts and the
non-Stripe state machines of 05 §6a.

**Depends on.** M4, M5. **Model.** opus (capacity locks, concurrent state changes, minors' data).

| # | Task |
|---|---|
| M6.1 | State-machine oracle parsed from 05 §6a Mermaid; domain transition tables for application, enrolment, waitlist entry, book fee, membership application, cancellation request, aid application, donation schedule item (T-SM-07) |
| M6.2 | Students with medical and photo consent (time + wording version), withdrawal effects, `medical_notes` visibility, `student.consent_changed` and `aid_document.url_issued` audit (T-FR-30) |
| M6.3 | Student applications (draft → submit → waitlist, two notification rows; the SetupIntent/card step arrives in M9) and withdraw; action routes from wrong states → 409 (T-SM-08) |
| M6.4 | Aid applications: presigned documents under the school-year folder, ownership 404, approve with % → 202 + repricing outbox rows, `aid_wrong_year`, duplicate per year (T-FR-04) |
| M6.5 | Admin enrolment: manual enrolment with `FOR UPDATE` capacity, move, waitlist place/cancel/reset, attendance PUT, class sessions with start times (T-FR-09); T-CON-01, T-CON-13 (waitlist `placement` op idempotent) |
| M6.6 | Approve is atomic (activation + outbox rows in one transaction) (T-FR-10), T-CON-04, T-CON-12 (withdraw vs approve) |
| M6.7 | Discount engine (FR-10): configurable discount objects, attach/detach per program, golden tests vs `financial_service` values (teacher, sibling tiers, aid) (T-FR-19) |

**FR/NFR.** FR-2, FR-5, FR-10, FR-12; NFR-21, NFR-22 (consent, minors).
**Test IDs.** T-FR-04, T-FR-09, T-FR-10, T-FR-19, T-FR-30, T-SM-07, T-SM-08, T-CON-01, T-CON-04, T-CON-12, T-CON-13.
**Acceptance.** N parallel enrolments for k seats give exactly k successes; every invalid transition is refused and
changes nothing; discount outputs equal the golden table; medical notes are omitted for roles without access.

---

## M7 – Stripe gateway, secrets & account registry

**Goal.** The only path to Stripe (ADR-06, 06 §2.4): the gateway with `Stripe-Context` and the pinned version, the
op table checked against the key-permission matrix, Secrets Manager access with a cache, the account registry with
verification and the ignore list (FR-15), and the CI org sandbox with the real key shapes.

**Depends on.** M4. **Model.** opus (payments, security).

| # | Task |
|---|---|
| M7.1 | Verification spikes in the Stripe sandbox, results recorded (and a change request if any fails): org-key access policies (00 OQ-6), per-account limiting (OQ-7), org-key rotation API (OQ-11), restricted org keys in an org sandbox (07 OQ-T1), embedded Checkout automation (OQ-T2), harness key destination/account changes (OQ-T3), `stripe listen` thin org events with `context` (06 OQ-B6) |
| M7.2 | `FakeStripeTransport` (script, fault injection, recording) in `tests/fakes`; autouse invariant fixture T-TEN-06 (every request has `Stripe-Context` of the flow's purpose, never `Stripe-Account`); `other-accounts-untouched` fixture (07 §2) |
| M7.3 | `adapters/stripe`: client per key role, `STRIPE_VERSION` constant + `check_stripe_version.py` (T-STR-27), `ops_table` vs `domain/payments/permissions.py`, refusal of raw strings / non-active refs / wrong mode (T-TEN-03), no context → refuse (T-STR-30), error mapping with headers stripped |
| M7.4 | `SecretProvider` via Powertools Parameters with a 5-min cache, fail closed, one reload on 401 (T-NFR-03, T-STR-33); `StripeAccountRef` resolver by purpose (T-TEN-02); registry cache ≤ 60 s |
| M7.5 | `/v1/admin/stripe-accounts` register → `pending` → `account_verify` outbox op (`GET /v1/account` checks) → publishable-key probe → `active`; each failure reason; deactivate with acknowledgement; reactivation; ignore list `/v1/admin/ignored-stripe-accounts` (T-FR-23, T-CON-09) |
| M7.6 | Account-connection machine incl. `active → pending (unreachable)` after 3 health failures (T-SM-09), unreachable account (T-STR-32), permission denied → `dead` (T-STR-34); outbox `stripe_call` key reuse and `gen` rule (T-OBX-04), `paused`/`dead` rules (T-OBX-08) |
| M7.7 | CI org sandbox wiring: `sabeel/ci/stripe/*` secrets via GitHub OIDC, Sys-L harness, serialized `concurrency` group, sandbox janitor; T-PERM-01, T-PERM-02 against the real `api`/`worker` key shapes; T-NFR-08 secret-pattern scan (`scan_secret_patterns.py`) |

**FR/NFR.** FR-15; NFR-18, NFR-27, NFR-28, NFR-29, NFR-30.
**Test IDs.** T-FR-23, T-TEN-02, T-TEN-03, T-TEN-06, T-STR-27, T-STR-30, T-STR-32, T-STR-33, T-STR-34, T-SM-09,
T-CON-09, T-OBX-04, T-OBX-08, T-NFR-03, T-NFR-08, T-PERM-01, T-PERM-02.
**Acceptance.** No code outside `app/adapters/stripe` imports `stripe` (lint fails otherwise); every recorded request
carries both headers; a registered sandbox account reaches `active` only after both verifications; the `api` key gets
403 on PaymentIntent, refund and payout calls in the sandbox; no Stripe key shape found in DB or logs.

---

## M8 – Stripe event ingestion & reconciliation

**Goal.** One org-level thin-event path (ADR-13, 03 §6): verify, check the registry, dedupe, enqueue, 200; the
worker re-fetches and applies forward-only transitions for all 22 event types; daily reconciliation and the
destination health check (03 §9).

**Depends on.** M7. **Model.** opus (payments, concurrency).

| # | Task |
|---|---|
| M8.1 | `POST /v1/stripe/events` with the `raw_body` dependency: signature (T-STR-37), context/mode/registry/ignore-list checks, `stripe_event` PK dedup, FIFO enqueue, 503 when the DB is down (T-API-09, T-STR-12) |
| M8.2 | Stripe state machines (attempt, subscription, refund, dispute, account connection) parsed from 03 §4; `apply()` forward-only and idempotent; unknown status stored raw and alerted (T-SM-01, T-SM-02, T-SM-03, T-SM-05) |
| M8.3 | Worker `stripe-events.fifo` handler: re-fetch under the stored context, lookup by `(account, object)`, handler table for the 22 `v1.*` types (03 §10), GiveWP/WordPress objects `ignored`; T-TEN-05, T-STR-31 |
| M8.4 | Duplicates and ordering: T-STR-13, T-STR-14 (Hypothesis permutations), T-CON-05, T-CON-06 |
| M8.5 | Unknown, pending, deactivated and ignored accounts: T-STR-28, T-STR-29 |
| M8.6 | `reconciliation` job R-1 … R-9 (gap-fill from watermark − 48 h, forward sync, mirror gaps, findings not changes, health failures) (T-REC-01, T-REC-02, T-REC-03, T-REC-05); `destination-health` job every 15 min (T-STR-15 integration level) |
| M8.7 | Sys-L: events from each CI account reach the right account (T-FR-24) with `stripe listen` / `stripe trigger` / `events resend` |

**FR/NFR.** FR-8, FR-16; NFR-28, NFR-30.
**Test IDs.** T-API-09, T-FR-24, T-STR-12, T-STR-13, T-STR-14, T-STR-15 (I), T-STR-28, T-STR-29, T-STR-31, T-STR-37,
T-TEN-05, T-SM-01, T-SM-02, T-SM-03, T-SM-05, T-CON-05, T-CON-06, T-REC-01, T-REC-02, T-REC-03, T-REC-05.
**Acceptance.** Every rejected event still gets 200 and a recorded reason; every permutation of a subscription's
events converges to Stripe's latest state; each of the 22 types has a handler (architecture test); a missing event is
filled by the next reconciliation.

---

## M9 – Payments I: Checkout & SetupIntent paths

**Goal.** The inline Stripe calls on `api` (plan → call → settle): donation, membership and book-fee Checkout,
the guest donation route with Turnstile, application SetupIntents and card attach, billing portal and payment
methods, with the `in_flight` idempotency variant and status polling (03 §5, §7).

**Depends on.** M6, M8. **Model.** opus.

| # | Task |
|---|---|
| M9.1 | `services/_idempotent.py` `in_flight` variant (2-min takeover); `payment_attempt` plan → call → settle; T-API-04 (checkout and SetupIntent cases), T-STR-16, T-CON-03 (one live attempt per subject) |
| M9.2 | Donation Checkout (min/max, `cad`, server-side price, quantity bounds, `return_path` allow-list) (T-FR-11); status poll `GET /v1/checkout-sessions/{id}` |
| M9.3 | Guest donations: `/v1/public/checkout-sessions` with `BotCheck` (Turnstile), donations + `mode=payment` only, no Customer, throttle (T-FR-29) |
| M9.4 | Application SetupIntent with `client_secret` + `publishable_key`, card attach (≥ 90 days valid), submit (T-FR-03); Checkout for book fees (T-FR-06 checkout part) |
| M9.5 | Membership: apply → approve → checkout on `membership`; `active` only from events; withdraw expires an open session (T-FR-17); external subscription mirrored as `origin=external` with a finding (T-FR-18) |
| M9.6 | Billing portal and payment methods; deactivate vs concurrent checkout (T-CON-10); Sys-L money paths: T-FR-12, T-STR-01, T-STR-05, T-STR-39 (Playwright harness, see T-R1), T-TEN-07, T-OBX-09 |

**FR/NFR.** FR-2, FR-3, FR-6, FR-9; NFR-20 (cards never reach the backend), NFR-23, NFR-30.
**Test IDs.** T-FR-03, T-FR-11, T-FR-12, T-FR-17, T-FR-18, T-FR-29, T-STR-01, T-STR-05, T-STR-16, T-STR-39,
T-CON-03, T-CON-10, T-TEN-07, T-OBX-09, T-API-04 (Stripe cases).
**Acceptance.** Parallel POSTs give one attempt and one `client_secret`; no request names an account; every object
is created only under its purpose's account in the sandbox; mutation score on the touched payment code ≥ 85 %.

---

## M10 – Payments II: off-session charges, subscriptions & scheduled jobs

**Goal.** Money movement through the outbox on `worker`: approval charges (book fee off-session PaymentIntent),
tuition subscriptions created now or deferred, scheduled donations, subscription changes, catalogue sync to Stripe,
and the retry/indeterminate-outcome rules of the failure matrix.

**Depends on.** M9. **Model.** opus.

| # | Task |
|---|---|
| M10.1 | Catalogue outbox ops: program create → product/price (`stripe_sync` pending → done), price change creates a new Price and archives the old (T-FR-07 Stripe part) |
| M10.2 | Approval charges: book-fee off-session PaymentIntent, tuition subscription now or `scheduled`; `tuition-scanner` job (T-FR-05 Sys-L); declines and auth-required (T-STR-02, T-STR-04, T-STR-06) |
| M10.3 | Retry and outcome rules: processing error (T-STR-07), 429/`lock_timeout` (T-STR-08), timeout with unknown outcome (T-STR-09), cached 5xx (T-STR-10), outage (T-STR-11), idempotency error (T-STR-35), key in use (T-STR-36) |
| M10.4 | Scheduled donations: `scheduled-donations` job → due items → off-session PaymentIntent; double run charges once (T-FR-13) |
| M10.5 | Subscription management: donation amount change, membership `amount_fixed` 409, cancel/resume, membership cancel approval (T-FR-14); book-fee mark-paid/exempt and cancellation approve → Stripe cancel (T-FR-06 remainder) |
| M10.6 | Dunning with test clocks: insufficient funds (T-STR-03), `past_due` (T-STR-23), `unpaid` (T-STR-24), `canceled` (T-STR-25) |

**FR/NFR.** FR-3, FR-4, FR-5, FR-6, FR-7, FR-8; NFR-8, NFR-23.
**Test IDs.** T-FR-05, T-FR-06, T-FR-07 (Stripe part), T-FR-13, T-FR-14, T-STR-02, T-STR-03, T-STR-04, T-STR-06,
T-STR-07, T-STR-08, T-STR-09, T-STR-10, T-STR-11, T-STR-23, T-STR-24, T-STR-25, T-STR-35, T-STR-36.
**Acceptance.** No Stripe write happens inside a transaction; every retry reuses the same key and frozen request;
`gen` rises only after "proven not executed"; non-payment routes keep working during a Stripe outage.

---

## M11 – Payments III: receipts, refunds, disputes & failure-matrix completion

**Goal.** CRA tax receipts (numbering, PDF, yearly aggregate), refund and dispute effects from events, amount
mismatches and double successes, completing every F-nn row.

**Depends on.** M10. **Model.** opus.

| # | Task |
|---|---|
| M11.1 | PDF library choice (06 OQ-B3, pure wheel, English only); receipt numbering via sequence; receipts only for app-created donations; yearly aggregate 202 → PDF (T-FR-15) |
| M11.2 | Identical-bytes resend (T-OBX-06); amount/currency mismatch → `needs_review` (T-STR-26); second succeeded attempt → `needs_review` + finance alert (T-STR-38) |
| M11.3 | Refunds from events: partial (T-STR-17), full (T-STR-18), failed (T-STR-19), with receipt void and yearly receipt reissue |
| M11.4 | Disputes from events: opened (T-STR-20), won (T-STR-21), lost (T-STR-22) |
| M11.5 | Failure-matrix audit: one test per F-01 … F-39, metric and alarm names per 03 §13 and 04 §2.4; mutmut must-kill list for payments has no survivors |

**FR/NFR.** FR-6, FR-8; NFR-23.
**Test IDs.** T-FR-15, T-OBX-06, T-STR-17, T-STR-18, T-STR-19, T-STR-20, T-STR-21, T-STR-22, T-STR-26, T-STR-38.
**Acceptance.** T-STR-01 … T-STR-39 all implemented at their 07 level; payments coverage ≥ 95 % line/branch;
mutation score ≥ 85 % with an empty must-kill survivor list.

---

## M12 – Phase-4 exit documents: Security, Migration, Ops runbooks

**Goal.** The three documents that 10-review-log §3 hands off and 08 P2-50 requires before phase 4 ends. These are
design documents; they go through review like any change to `docs/proposed/`.

**Depends on.** Runs alongside M7–M11. **Model.** opus (security).

| # | Task |
|---|---|
| M12.1 | Security doc: privacy procedure and retention, break-glass role, checkov skip review, CMK and secret policies, Stripe org-key access policies and compromise runbook, Dashboard roles/2FA, RBAC review, DMARC, PII/PAN canary corpus, 404-vs-403 rule, Turnstile privacy notice, consent wording (full list: 10-review-log §3) |
| M12.2 | Migration doc: ADR-12 runbook with the ADR-06 (e) steps, verified backup, point of no return, ETL per 05 §9 with gates, ignore-list seeding, WordPress membership link, legacy key roll, DNS records, Amplify switch (full list: 10-review-log §3) |
| M12.3 | Ops runbooks: NAT AZ switch, DLQ redrive (incl. `ops-alerts`), alias rollback, PITR restore by the break-glass role and adoption by Terraform, with the `break_glass_role_arn` key-policy variable (CR-6 §2.3), quarterly restore drill; per-alarm runbook lines (04 §2.4) |

**FR/NFR.** NFR-18, NFR-21, NFR-22, NFR-26 (supporting).
**Test IDs.** None of its own; the docs name T-MIG-05, T-NFR-08 and T-AUZ/T-TEN as evidence.
**Acceptance.** All three docs exist under `docs/proposed/`, cover every 10-review-log §3 item, and are approved by
the owner (09 phase 4 exit gate).

---

## M13 – Notifications (SES, templates en/ar)

**Goal.** All 22 app emails (04 §1.3) sent from `notification` rows via SQS → `worker` → SES, in English and Arabic
for customers, with suppression and SES event handling.

**Depends on.** M4, M6, M9. **Model.** sonnet.

| # | Task |
|---|---|
| M13.1 | Template store `<key>/<version>/<locale>/{subject,text,html}`, Jinja2, Arabic `dir="rtl"`, snapshot tests per locale (CI fails if a locale is missing) |
| M13.2 | `adapters/aws/ses.py`, `notifications` queue handler, `NOTIFICATIONS_MODE` off/log/live, suppression honoured |
| M13.3 | Wire triggers 1–10 and 13–24 of 04 §1.3 into their business transactions (one row per trigger, dedupe key, locale from `email_locale`/`guest_locale`) (T-FR-26); recipient-list routing (T-FR-21 mail part) |
| M13.4 | `ses-events` handler (bounce, complaint, reject) → row status + `email_suppression`; Terraform `modules/email` (identity, DKIM, MAIL FROM, configuration set `sabeel`, SNS `ses-events`); T-FR-27 prepared for staging |

**FR/NFR.** FR-2, FR-5, FR-6, FR-13; NFR-11, NFR-31 (see G-8).
**Test IDs.** T-FR-21 (mail part), T-FR-26, T-FR-27 (runs on staging in M16).
**Acceptance.** Every catalogue row has templates in each required locale; resending renders identical bytes;
suppressed addresses are skipped; the Arabic text review by the owner's staff reviewer is requested (08 P2-39).

---

## M14 – Observability, alerts & audit

**Goal.** Metrics, alarms, dashboards and the in-portal alerts feed of 04 §2, plus the audit trail.

**Depends on.** M4, M13. **Model.** sonnet.

| # | Task |
|---|---|
| M14.1 | Metrics allow-list enum of 04 §2.3 (names and dimensions), EMF flush per invocation; `stripe.call` and `payment.result` log lines |
| M14.2 | Alarm catalogue oracle from 04 §2.4; `modules/observability` part 2: every alarm with explicit `treat_missing_data`, SNS alarm and OK actions; dashboards (T-NFR-12 INF part) |
| M14.3 | `ops-alerts` queue handler → `ops_alert` rows (SNS-shaped CloudWatch, RDS event and Budgets messages; redelivery adds nothing); `GET /v1/admin/alerts` (T-NFR-16); `alert_catalog.py` (runbook per alarm) |
| M14.4 | `synthetic-check` job (`GET /v1/health` on the public domain); audit events for the actions listed in 04 §2.5 written in the business transaction |

**FR/NFR.** NFR-19, NFR-24, NFR-26 (SLO measurement).
**Test IDs.** T-NFR-12, T-NFR-16.
**Acceptance.** Every 04 §2.4 alarm exists in Terraform with both actions; a firing alarm appears in
`/v1/admin/alerts` and disappears after OK; only Admin and SchoolAdmin can read it.

---

## M15 – Retention & privacy jobs

**Goal.** The `housekeeping` purges of 05 §7 and the privacy export (08 P2-9, P2-10).

**Depends on.** M6, M11, M14. **Model.** opus (deletion of personal data, security).

| # | Task |
|---|---|
| M15.1 | Student anonymisation 7 years after the last enrolment; aid documents and S3 objects 7 years after their school year; homework (T-NFR-13) |
| M15.2 | Money retention by tax year + 7 in FK order, receipt PDFs, `receipt_counter` kept, `purge_audit` cutoff guard, profile anonymisation + Cognito user deletion (T-NFR-15) |
| M15.3 | `privacy_export` job (operator-run) returning everything about one family and nothing else (T-NFR-14); housekeeping poll open/close and saved-card expiry check (F-04 job part) |

**FR/NFR.** NFR-21, NFR-22, NFR-24.
**Test IDs.** T-NFR-13, T-NFR-14, T-NFR-15.
**Acceptance.** With a frozen clock, nothing is purged one day early, a second run changes nothing, and live
subscriptions and their references survive.

---

## M16 – Delivery pipeline & deployed environments

**Goal.** The `main.yml`, `nightly.yml` and `pre-release.yml` workflows of ADR-09 and 06 §5: one zip promoted
staging → approval → prod, migrations by CI, alias rollback, drift detection, and the staging-only system tests.
Staging and prod changes go only through CI with human approval.

**Depends on.** M1–M15 (staging can start earlier, once the owner has applied the legacy account bootstrap). The manual approval step needs G-15. **Model.** sonnet; M16.1 opus.

| # | Task |
|---|---|
| M16.7 *(opus, first)* | RDS statements in the CI boundaries (CR-6 §2.2), T-TF-07 re-run; the admin applies the bootstrap before the first CI apply of `module "database"` |
| M16.1 *(opus)* | `main.yml`: upload zip → staging apply (`ci-apply-staging`) → `migrate` → alias move → smoke + Sys-L → copy zip → prod plan artifact → GitHub `production` approval → apply saved plan → `migrate` → alias → smoke |
| M16.2 | Root plan tests per env tfvars: reserved concurrency ≤ 56, SnapStart only in prod, NAT type, `nat_az = b` replaces only NAT/route/EIP association, throttles, secret policies (T-TF-03) |
| M16.3 | `nightly.yml`: drift `plan -detailed-exitcode` opens an issue (T-TF-06), apply tests, Hypothesis 1,000, Schemathesis deep against staging, mutmut, thin-event fixture drift check, `pip-audit`, janitor, concurrency tests ×3 |
| M16.4 | Custom domain without stage (T-NFR-09); alias rollback ≤ 5 min with the previous code on the new schema (T-NFR-04); SnapStart after-restore hook proved on staging (06 B-R2) |
| M16.6 | `preview.yml` (CR-3 §2.1): manual create or destroy of a dev stack `sabeel-dev-<name>-` from a branch with `ci-dev`; hourly destroy of stacks past `ExpiresAt` (8 h); registration of the developer's Stripe sandbox and the stack's org destination (manual step if 07 OQ-T3 says no API) |
| M16.8 | A manual workflow that invokes `migrate` with `bootstrap_admin_email` once per environment (CR-7 §2.2) |
| M16.5 | Sys-S suite on staging: real Cognito (T-FR-02), gateway public routes and 401s (T-AUZ-05), SES simulator (T-FR-27), org destination health (T-STR-15 Sys-S) |

**FR/NFR.** FR-1, FR-16; NFR-5, NFR-17, NFR-26.
**Test IDs.** T-TF-03, T-TF-06, T-NFR-04, T-NFR-09, T-FR-02, T-AUZ-05, T-FR-27 (run), T-STR-15 (Sys-S).
**Acceptance.** A merge to `main` reaches staging automatically and prod only after approval; the same sha256 zip runs
in both; rollback works in ≤ 5 min; nightly drift is zero.

---

## M17 – System, load & security test campaign

**Goal.** The pre-release tier of 07 §5: full Sys-L and Sys-S suites, load tests, game days and restore drills that
give the NFR-26 verdict before cutover.

**Depends on.** M16. **Model.** opus (security, load, resilience).

| # | Task |
|---|---|
| M17.1 | k6 scripts and thresholds: steady 5 rps (T-LOAD-01), peak minute 38 rps after idle (T-LOAD-02), ramp to the 50 rps throttle (T-LOAD-03), forced cold starts (T-LOAD-04); load profile from NFR-1, NFR-3, NFR-6, NFR-9, NFR-16 (as-is observations) |
| M17.2 | Stripe-route latency on staging, p99 < 3 s for the 11 routes (T-LOAD-05); 1,000-event burst (T-LOAD-06); 10× seeded data EXPLAIN on hot routes (T-LOAD-07) |
| M17.3 | Game day: forced RDS failover (T-NFR-02); PITR restore drill (T-NFR-05); secret-rotation rehearsal; destination disable/enable alarm test |
| M17.4 | Full Sys-L suite with test clocks and T-PERM-01/02 re-run; Sys-S failure matrix on the staging org sandbox; account-isolation suite on staging |
| M17.5 | Security review against the M12 Security doc: T-AUZ/T-TEN evidence pack, canary corpus run, checkov/gitleaks/pip-audit clean, coverage gate 92 %/88 % on `app/` |

**FR/NFR.** NFR-2, NFR-4, NFR-5, NFR-7, NFR-10, NFR-13, NFR-14, NFR-26; FR-16.
**Test IDs.** T-LOAD-01, T-LOAD-02, T-LOAD-03, T-LOAD-04, T-LOAD-05, T-LOAD-06, T-LOAD-07, T-NFR-02, T-NFR-05, T-NFR-17.
**Acceptance.** Every pre-release item of 07 §5 passes; p99 < 1 s on standard routes and < 3 s on the Stripe routes;
0 throttles and 0 5xx at the peak minute; RDS connections ≤ 56. Prod load tests run only before cutover, with
synthetic data deleted afterwards (07 T-8, T-R6).

---

## M18 – Data migration & cutover

**Goal.** The big-bang cutover of ADR-12, rehearsed twice, following the M12 Migration doc.

**Depends on.** M17, M12. **Model.** opus (migration, payments, security).

| # | Task |
|---|---|
| M18.1 | ETL framework (05 §9) with dry-run report and gates; identity, Cognito lazy migration trigger (UserMigration) and bulk import plan |
| M18.2 | ETL rules: consent (T-MIG-07), gender mapping by Hafiz Boys/Girls enrolments (T-MIG-08), aid documents to year folders (T-MIG-09); `dependants` migrated once (NFR-15, T-MIG-11) |
| M18.3 | Registry seeding with the 3 account IDs and publishable keys, ignore list for non-app accounts; mirrors rebuilt from Stripe; post-ETL secret-pattern scan |
| M18.4 | Discount replay of every live tuition subscription, zero unexplained differences (T-MIG-10) |
| M18.5 | Legacy backup verified with a test restore (T-MIG-06); rehearsal 1 (after the website team's GiveWP check, 00 OQ-8) and rehearsal 2 |
| M18.6 | Cutover: freeze ≤ 1 day → ETL → enable the org destination → roll legacy keys (point of no return) → Amplify `main` to the new API → replay → reconcile; DNS by hand at the provider |

**FR/NFR.** NFR-15, NFR-17, NFR-18; FR-9 (WordPress membership link), FR-15, FR-16.
**Test IDs.** T-MIG-06, T-MIG-07, T-MIG-08, T-MIG-09, T-MIG-10, T-MIG-11.
**Acceptance.** 09 phase 6 exit gate: discount replay differences all explained, backup restore-tested before the
freeze, fix-forward only after the point of no return.

---

## Coverage check

Checked mechanically against 07 §4 (178 test IDs after CR-3), FR-1 … FR-16, NFR-1 … NFR-31 and F-01 … F-39 (script:
every ID appears in at least one milestone above).

| Item | Result |
|---|---|
| Test IDs (178) | All assigned. Split IDs: T-FR-06, T-FR-07, T-FR-21 (CRUD in M5/M6, Stripe or mail part later), T-API-04 (M3 non-Stripe, M9 Stripe), T-STR-15 and T-FR-27 (integration earlier, staging in M16) |
| FR-1 … FR-16 | All assigned |
| NFR-1 … NFR-31 | All assigned. NFR-1, 3, 6, 9, 16 are as-is observations used as the load profile (07 §4.5, M17) |
| Failure matrix F-01 … F-39 | All assigned through T-STR-01 … T-STR-39 (M7–M11), audited in M11.5 |

## Gaps and design conflicts

Open gaps need the owner's decision or a change request before the affected milestone starts. Per CLAUDE.md, code
does not work around them. Resolved gaps stay listed for traceability; [CR-3](../proposed/cr-3-environments.md)
records the answers.

| # | Gap | Status | Affects | Resolution |
|---|---|---|---|---|
| G-1 | The design had no dev environment and only `infra/envs/{staging,prod}` | **Resolved** (CR-3 P3-1) | M1, M16 | On-demand dev stacks, one per developer, in the dev account; root `infra/envs/dev/` |
| G-2 | 07 §2 still uses multi-school fixtures (`two_schools`, `make_school`, `login_as(role, school)`, other-school checks); T-FR-24 and T-CON-09 mention schools. ADR-07 has one school and no `school_id` (08 P2-7) | **Resolved** (CR-3 P3-8) | M0.4, M3, M7–M8 | Fixtures built around the 3 Stripe accounts (`three_accounts`, `other-accounts-untouched`) |
| G-3 | Public route count 9 vs 11 | **Resolved** (CR-3 §4) | M3, M16 | 11; the 02 §2 list is the oracle |
| G-4 | Stripe-waiting routes 10 (NFR-26) vs 11 | **Resolved** (CR-3 §4) | M3, M17 | 11; NFR-26 in `docs/current` is read as 11 |
| G-5 | CI org sandbox 4 vs 5 accounts | **Resolved** (CR-3 P3-4) | M7.7, M8.5 | 4 for now; grows with the app accounts |
| G-6 | Table count 60 vs 58 | **Resolved** (CR-3 §4) | M2.5 | 60 (counted from the DBML); T-MIG-02 compares table by table |
| G-7 | ADR-10 and 06 §1 assumed the old repo | **Resolved** (CR-3 P3-6) | M0 | New repo; no legacy removal |
| G-8 | NFR-11, 12, 15, 27, 31 cited by no test | **Resolved** (CR-3 §5) | M4, M7, M13, M17, M18 | Citations added; new T-MIG-11 and T-NFR-17 |
| G-9 | Staging and prod live in the prod account, which no workstation may touch | **Resolved** (CR-3 P3-2) | M16–M18 | CI only; the owner applies the legacy account bootstrap once |
| G-10 | Verification items not yet run | **Partly resolved**: OQ-6 answered by the owner (P3-3) | M0.6, M7.1 | The rest (00 OQ-7, OQ-11; 03 OQ-S6–S8; 07 OQ-T1–T3; 06 OQ-B5, OQ-B6, B-R4; 01 OQ-A8) are checks, not owner questions: run as spikes, and raise a CR on any failure |
| G-11 | Lambda quota is 10 in both the dev and the legacy account | **Resolved in design** (CR-3 §2.4); owner actions in M0.7 | M3.7 onward | Dev stacks reserve no concurrency; legacy account raised to 1,000 before staging |
| G-12 | The Security, Migration and Ops-runbook docs don't exist yet | Planned | M12, M18 | Written in M12 |
| G-13 | Old experiments in the dev account | **Resolved** (CR-3 P3-5) | M1 | Deleted before deploy; never adopted by Terraform. Who deletes them and when: G-16 |
| G-14 | The dev account (851725288046) is the only account of a personal AWS Organization, outside the Sabeel Organization: its costs are not covered by the Sabeel credits, and other developers have no access to it except through CI | **Resolved** (CR-3 P3-9) | M1 (dev bootstrap), M16.6 | Keep the dev account for now; developers use it through `preview.yml` |
| G-15 | The repo has no GitHub remote. CI, the OIDC trust policies (which name the repo) and the manual prod approval depend on where it lives. On GitHub Free, Pro and Team, environment required reviewers work only in public repos | **Resolved** (CR-3 P3-10, P3-12): repo `Saher-Anwar/Sabeel-V2` is public, so environment required reviewers work | M0.6, M1.1, M16.1 | If the repo goes private again, a CR picks another approval mechanism before the next prod deploy |
| G-16 | The dev account still holds the old experiments (checked 2026-12-05): the SAM bootstrap stack and bucket, `dev-sabeel-content`, an Elastic Beanstalk bucket, 5 Lambdas, the `ProjectLauncherAPI` REST API, an EventBridge connection and its secret, the `Bill_Watch` alarm and 19 IAM roles | **Resolved**: deleted 2026-12-05, `Bill_Watch` kept (CR-3 P3-11, §2.6) | First dev apply | — |
| G-17 | The per-environment permissions boundary (01 §8.1) is one managed policy, capped at 6,144 characters. IAM `CreatePolicy` rejects a wildcard service in a resource ARN, so every named service needs its own ARN per name prefix (dev has two: `sabeel-dev-`, `sabeel-tftest-`). With the M1 services (budgets, CloudTrail, IAM, KMS aliases, logs, SNS, S3, secrets, EC2 and KMS by tag) the boundaries are dev 5,811, staging 5,505, prod 5,442 characters. Adding Lambda, SQS, RDS, Scheduler, SES, CloudWatch alarms and the tag-based API Gateway, Cognito and ACM does not fit the dev boundary (measured: over 6,144 even without statement ids) | **Closed** 2026-12-05 by CR-5 | M3 onward (first milestone that adds a service to the boundary) | Needs a CR before M3. Options: (a) one dev prefix, e.g. the nightly tests use `sabeel-dev-tftest-` (CR-3 §2.5), which halves the dev ARNs; (b) tag-based (`aws:ResourceTag/Environment`) allows for the services whose actions support it, names only for the rest; (c) drop the account id from the named ARNs |
| G-18 | A CI deploy role cannot adopt what AWS creates untagged with a VPC: the default security group (`aws_default_security_group` in `modules/network` revokes its rules and tags it) and the default network ACL (subnets return to it when `aws_network_acl.isolated` changes). The boundary allows EC2 calls only on resources tagged with the role's environment, and `DenyTagAdoption` blocks tagging untagged ones, so a CI apply of `modules/network` fails. Local dev applies work because they run as an admin (found by the M1 code review) | **Closed** 2026-12-05 by CR-5 | M16 (first CI apply: `preview.yml`, staging) | Needs a CR. Options: (a) stop managing the default security group and accept checkov CKV2_AWS_12 (nothing is attached to it); (b) the owner locks the default security group once per VPC, out of band; (c) the boundary allows these calls on the env's VPCs by `ec2:Vpc`, with the VPC ARNs added to the bootstrap after the first apply. Test with a CI-role apply before M16 |
| G-19 | Staging and prod use the dev account until the legacy account is bootstrapped (CR-4, P4-1). Prod may hold synthetic data only, and the cutover needs prod in the legacy account (08 P2-25) | **Open** (temporary by design) | Before M18; budget raise before the first staging apply (M16) | The move in CR-4 §4: legacy bootstrap, destroy what CI applied here, `hosts_staging_prod = false`, provider guards and prod's trail back, GitHub secrets |
| G-20 | Nothing creates the roles of 05 §7 on RDS. `scripts/db_setup.py` does it for local and CI with passwords; on RDS the login roles need `rds_iam` and no password, and the only admin is the master user, whose secret is break-glass only (01 A-6). On PostgreSQL 16+ a CREATEROLE admin must also hold SET on `app_owner` to create the schema it owns (found in M2) | **Resolved in design** (CR-6 P6-1): `migrate` creates the roles with the master secret | M3.9 | Build and run it in dev; `app/db/roles.py` already grants `rds_iam` when the role exists |
| G-21 | The CI deploy boundaries (01 §8.1) have no RDS statements: a CI apply of a root with `module "database"` cannot create the instance, its subnet and parameter groups, the managed master secret (named `rds!db-…`, outside `sabeel/<env>/*`) or its log groups (`/aws/rds/instance/sabeel-<env>-db/…`, outside `log-group:sabeel-<env>-*`). Local dev applies work because they run as an admin. The T-TF-07 reserve (G-17) counted RDS by name | **Resolved in design** (CR-6 P6-2): RDS and its logs by name, the `rds!*` secret by the `Environment` tag RDS copies onto it | M16.7 (before the first CI apply) | T-TF-07 with the real statements; the first CI apply proves them |
| G-22 | The `operation` view (05) does not say how `paused` outbox rows map to an operation status or how `resource_url` is built; `product_donation_stats` needs the payment queries | **Resolved in design** (CR-6 P6-5, P6-6): `paused` shows `queued`; the route builds `resource_url` | M4.8 (`operation`), M9 (`product_donation_stats`) | A migration adds each view with its milestone |
| G-23 | `scripts/seed_local.py` (06 §1) has no task in any milestone, and T-MIG-05 asks for the previous release's seed data | **Resolved in design** (CR-6 P6-4): `seed_local.py` in M3, extended per milestone | M3.8 | Until then `make expand-contract` runs without `SEED=--seed` |
| G-24 | Only the deploy roles may create grants on the data CMK (M2, M1-12). A point-in-time restore or snapshot copy (01 §9: DB corruption, RTO ≤ 2 h) needs `kms:CreateGrant` too, so a human admin cannot restore by hand | **Resolved in design** (CR-6 P6-3): break-glass role in the CMK's RDS-only `CreateGrant` statement | M12.3 | `break_glass_role_arn` variable and the restore runbook |
| G-25 | JIT needs the user's email (`app_user.email` NOT NULL, 05 links migrated users by email), but an access token has no email, C-16 used only `sub` and `api` may call no Cognito admin API (found in M3) | **Resolved in design** (CR-7 P7-1): a Pre Token Generation trigger adds the verified `email` claim | M3.3, M3.7 | — |
| G-26 | Nothing puts the default roles of 02 §2 into a deployed database, and only `rbac.manage` assigns roles, so nobody can become the first Admin (found in M3) | **Resolved in design** (CR-7 P7-2): migration `0002` seeds them; `migrate` assigns the first Admin | M3.3, M3.9, M16.8 | — |
| G-27 | 02 C-9 requires `Idempotency-Key` on every POST but `/stripe/events` and `/uploads`, including the guest `POST /v1/public/checkout-sessions`; `idempotency_key.app_user_id` is NOT NULL and a guest has no user (found in M3) | **Open** | M9 | Needs a CR before M9: e.g. exempt the guest route (the Turnstile token is single-use), or a nullable user with a guest scope |
| G-28 | 02 §2 gives Teacher `school.read`, `school.medical` and `school.attendance` on "own classrooms", but role data holds only permissions and program types (`role_program_scope`), so the restriction cannot be stored or applied to a custom role (found in M3) | **Open** | M5 (T-FR-08), M6 | Needs a CR before M5: e.g. a role flag "own classrooms only" next to `role_program_scope`, or the restriction tied to the teacher record |
| G-29 | `GET /v1/products` (and `/{id}`) is one of the 11 public gateway routes, so it carries no JWT and the app cannot see a `catalog.manage` caller, yet 02 §3.7 says managers see every product there (found in M3) | **Open** | M5 (T-FR-16) | Needs a CR before M5: e.g. a JWT route `GET /v1/admin/products`, or the managed list as a filter on an authenticated route |
| G-30 | CR-7 §2.2 lets an admin rename a system role, but the code finds Teacher (teacher record on assign and revoke) and Admin (first-Admin bootstrap) by name, so after a rename of Teacher an assignment creates no teacher record (found in M3 code review) | **Open** | M5 (T-FR-08) | Needs a CR before M5: e.g. system roles keep their name (409 on rename), or a stable key column seeded by `0002`; G-28 may settle it with the teacher restriction |

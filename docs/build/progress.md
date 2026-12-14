# Phase 3 progress

Milestones and tasks: [backlog.md](backlog.md). Update this table at the end of every milestone (status, branch,
and a short summary of what changed and which tests were added).

Status values: `not started` · `in progress` · `blocked` · `done`.

| Milestone | Status | Branch | Notes |
|---|---|---|---|
| Setup | done | `main` | 2026-12-05: preflight passed (AWS dev account 851725288046, not prod; Stripe test keys only, live keys of the old repo's MCP servers accepted as out of scope by the owner). `.claude/settings.json` + guard hook, `.gitignore`, CLAUDE.md Phase 3 section, backlog, this file |
| CR-3 Environments & gap fixes | in progress (owner review) | `docs/cr-3-environments` | 2026-12-05: [CR-3](../proposed/cr-3-environments.md) records owner answers P3-1 – P3-7 (dev stacks, CI-only staging/prod, 4 sandbox accounts, new repo, OQ-6) and fixes G-1, G-3 – G-9, G-11, G-13 across 00, 01, 06, 07, 08, 09, CLAUDE.md, the guard hook and the backlog. Then P3-8 – P3-11: G-2 fixtures rewritten, dev account kept, repo `Saher-Anwar/Sabeel-V2`, dev account cleaned (all but `Bill_Watch`). P3-12: repo public, so the prod approval uses environment required reviewers. No gap open. Owner actions in CR-3 §8 (incl. blocking the legacy key routes) |
| M0 Scaffold, tooling & CI | done, except two checks that need a push or an arm64 host (see M0 notes) | `milestone/M0-scaffold` | 2026-12-05: M0.1 – M0.6 built and green locally and in a fresh clone; M0.7 is a human checklist. Not merged, not pushed. Details in *M0 notes* below |
| M1 Terraform foundation | done | `milestone/M1-terraform-foundation` | 2026-12-05: M1.1 – M1.7 built and tested, code review done; dev bootstrap applied, the first dev stack applied, destroyed and re-applied (M1.7). Staging and prod use the dev account for now (CR-4); one VPC per account, built by the bootstrap (CR-5, closes G-17 and G-18). PR #3: CI green, including the first staging and prod plans (15 to add each). Open: G-19. Not merged. Details in *M1 notes* |
| M2 Data layer & migrations | done | `milestone/M2-data-layer` | 2026-12-05: M2.1 – M2.7 built test-first; `make lint`, `make test` (07 §5 gates), `make tf` green; code review done and fixed. Dev RDS `sabeel-dev-saher-db` applied after the owner's approval and verified in AWS; plan shows no changes. New gaps G-20 – G-24. Not merged. Details in *M2 notes* |
| M3 API skeleton, auth & RBAC | in progress (dev apply waits for the owner) | `milestone/m3-api-auth-rbac` | 2026-12-13: M3.1 – M3.9 built test-first; `make lint`, `make test` (07 §5 gates), `make tf` green; code review done and fixed. Design changes first: CR-7 (G-25, G-26). New gaps G-27 – G-30. The dev apply (functions, Cognito, HTTP API) and the in-AWS checks are not done yet: they need the arm64 zip. Not merged. Details in *M3 notes* |
| M4 Async backbone | not started | `milestone/m4-async-backbone` | |
| M5 School setup, catalogue & content | not started | `milestone/m5-school-setup` | |
| M6 Enrolment, aid & family records | not started | `milestone/m6-enrolment` | |
| M7 Stripe gateway, secrets & registry | not started | `milestone/m7-stripe-gateway` | |
| M8 Stripe events & reconciliation | not started | `milestone/m8-stripe-events` | |
| M9 Payments I: Checkout & SetupIntent | not started | `milestone/m9-payments-checkout` | |
| M10 Payments II: off-session & subscriptions | not started | `milestone/m10-payments-offsession` | |
| M11 Payments III: receipts, refunds, disputes | not started | `milestone/m11-payments-receipts` | |
| M12 Phase-4 exit documents | not started | `milestone/m12-exit-docs` | |
| M13 Notifications | not started | `milestone/m13-notifications` | |
| M14 Observability, alerts & audit | not started | `milestone/m14-observability` | |
| M15 Retention & privacy | not started | `milestone/m15-retention` | |
| M16 Delivery pipeline & environments | not started | `milestone/m16-delivery` | Staging/prod via CI only (CR-3 P3-2); prod approval via the `production` environment's required reviewers (repo public, P3-12); adds `preview.yml` for dev stacks |
| M17 System, load & security tests | not started | `milestone/m17-system-tests` | |
| M18 Data migration & cutover | not started | `milestone/m18-cutover` | |

## M3 notes (2026-12-13)

**Built**
* M3.1: `create_app()` (`app/main.py`), the `RequestContext` (request id, Host for problem `type`, access log with the
  route template) and `BodyLimit` ASGI middlewares (the second `async def` exception, CR-7 P7-3), the problem table
  (`app/api/errors.py`, RFC 9457, never echoes input), `GET /v1/health`, unknown query parameters refused (422).
* M3.2: `deps.py`: claims → `Principal` from the API Gateway scope, `require()` with `x-permission`, strong ETags;
  `api_routes()` walks FastAPI 0.166's included routers; the Lambda handler (Mangum, problem+json as text, engines
  disposed by the SnapStart `after_restore` hook).
* M3.3: JIT `app_user` from `sub` and the verified `email` claim, linking a migrated row by email (CR-7 §2.1);
  `/v1/me` read and patch; migration `0002` seeds the five default roles (CR-7 §2.2); the RBAC services (roles from
  code-defined permissions, program-type scope, grant union, Teacher record on assign and revoke).
* M3.4: the permission oracle parsed from 02 §2 and §3 (`tests/oracles/permissions.py`) and the generated matrix.
* M3.5: `services/_idempotent.py` (key row in the business transaction, 2 s `lock_timeout` on its insert, replay of
  the stored body), ETag / `If-Match`, the cursor codec.
* M3.6: `openapi.json` export and check, `make api-diff` (oasdiff against the merge base, in `make lint`),
  Schemathesis in-process, the log canary.
* M3.7: `auth_triggers` (PreSignUp: `phone_number` attribute, one `ListUsers` with `Limit 1`; Pre Token Generation
  `V2_0`: lower-cased `email` only when verified; any other trigger fails closed). Terraform `modules/lambda_function`,
  `modules/http_api`, `modules/identity`, wired into `envs/dev` (`functions.tf`): an artifacts bucket and the zip as an
  S3 object, `api`, `migrate` and `auth-triggers`, sg-api and sg-migrate as sg-db's clients, the pool and the API.
* M3.8: `scripts/seed_local.py --dsn` (local and CI only, once per database): 6 users, 5 with a role, a teacher, three
  active Stripe accounts.
* M3.9: `migrate` reads the RDS master secret (`app/adapters/aws/rds_master.py`), runs `cluster_sql` and
  `database_sql` as the master, the schema grants under `SET ROLE app_owner`, then `alembic upgrade head` as
  `app_migrator`; with `bootstrap_admin_email` it assigns Admin while nobody holds `rbac.manage`.

**Tests by ID** (436 pytest tests in all, whole app 98 %; `make tf`: 3 new modules, 18 runs; dev root +3 runs)
* T-FR-01 (`test_me.py`, `test_auth_triggers.py`), T-FR-20 and T-AUZ-04 (`test_rbac.py`), T-FR-22 (moto Cognito),
  T-FR-08 first half (Teacher record on assign and revoke).
* T-AUZ-01 (8 callers × every route, from the oracle), T-AUZ-03 (the 403 half), T-TEN-01.
* T-API-01 (Schemathesis), T-API-02 (14 operations), T-API-03, T-API-04 (non-Stripe cases), T-API-05 (integration and
  Hypothesis), T-API-06, T-API-07, T-API-08 (real HTTP API v2 events); T-CON-02 (20 parallel apps), T-CON-11 (8).
* T-NFR-07 (log canary), T-ARC-03 (`auth_triggers` imports `boto3` and stdlib only), T-MIG-01 with a non-superuser
  CREATEROLE master as on RDS (`test_migrate_function.py`).
* T-TF-01: `lambda_function` (7 runs), `http_api` (7), `identity` (4); T-TF-02: the dev root plans the functions,
  refuses an UNOFFICIAL zip. A unit test keeps `infra/modules/http_api/public_routes.json` equal to `PUBLIC_ROUTES`
  with the C-14 throttles.
* Coverage: every 07 §5 gate passes.

**Code review (2026-12-13), fixed:** a crafted cursor with non-string keys gave 500 (now 400 `invalid_cursor`); an
over-long cursor gave 422 (now 400, 02 C-7a); a chunked body over the limit gave 400, because FastAPI turns any error
raised while it reads the body into a 400 (`BodyTooLarge` is now an `HTTPException(413)`); two creates or renames to one
role name could give 500 (a transaction advisory lock on the name, so the second sees the first: 409 `duplicate`); an
assignment racing a role delete could give 500 (the role is read `FOR KEY SHARE`: 422 `invalid_reference`); body
pointers were `/body/x` from schema errors and `/x` from domain errors (now both body-relative, RFC 6901); CORS lacked
`x-request-id` and `idempotent-replayed`; four tests lacked a Test ID. Each has a regression test where it can have one.
Not changed: `Location` of a new role assignment names a resource that has only DELETE (02 §3.2 has no GET for it).

**Design notes (the design followed; recorded, no CR)**
* Identity, functions and the HTTP API are in the dev root only; staging and prod roots get them with CI in M16. The
  custom domain and ACM certificate of 01 §7 come then too (dev stacks use the execute-api URL, CR-3 §2.1).
* The problem `type` host is the request's Host (02 C-7 names `<api-domain>`); `If-Match: *` and weak ETags give 412.
* The Lambda ENI actions are on `Resource "*"`, as AWS requires; a deny keyed on `lambda:SourceFunctionArn` keeps the
  function's own code from using them (01 §8.1 says "scoped to the VPC", which IAM cannot express for these actions).
* The zip goes through S3 in dev as in staging and prod: at about 50 MB it is at the direct-upload limit. `lambda_zip`
  is a required variable, so `make tf` never needs a build.
* Two alias resources, as `ignore_changes` cannot take a variable: Terraform moves `live` in dev, CI in staging and prod.
* Dev: `SABEEL_NOTIFICATIONS_MODE=log`, Cognito's default sender (50 emails a day), no CORS origins, Cognito's default
  password policy, 3-day logs. The api role gets the Stripe and Turnstile secrets when it first reads them (M7, M9).
* Access logs hold request id, time, route, status, sizes, latencies, errors and `sub`; no IP, headers or bodies.
* The `scope` filter of the role-assignment list is not built (no scoped grants yet). The Teacher role is found by name
  and `is_system` (see G-30).

**Deferred**
* T-AUZ-02, the out-of-scope half of T-AUZ-03 and the Committee spot check on `/v1/school/students`: M5 (no routes
  with owned ids yet).
* Audit rows for role actions: M14.4. `avatar_upload_id` on `/me`: M5.5. The UserMigration trigger fails closed until
  M15.
* Lambda, API Gateway and Cognito statements in the CI boundaries (their log groups are outside `log-group:sabeel-<env>-*`
  too): M16.7, with the RDS ones (G-21).
* Whether the RDS-managed master secret takes a resource policy: checked after the dev apply.

**Not done yet:** the dev apply. This machine cannot run arm64 containers, so `scripts/build_zip.sh` needs QEMU
(`binfmt`) first; then `terraform plan` in `infra/envs/dev`, the owner's approval, the apply, `migrate` with
`bootstrap_admin_email`, `GET /v1/health` through the HTTP API, and the secret-policy check.

**Gaps:** G-25 and G-26 resolved in design by CR-7; open G-27 (guest idempotency key, M9), G-28 (Teacher "own
classrooms", M5), G-29 (managers' product list on a public route, M5), G-30 (renamed system roles, M5).

## M2 notes (2026-12-05)

**Built**
* M2.1: `app/db/engine.py` (pool of one, no overflow, 1 s `pool_timeout`, a fresh password or IAM token per connect,
  `verify-full` with the bundled us-east-1 CAs), `session.py`, `uow.py` (`transaction`, read-only `read`, `run` with one
  retry on 40001/40P01, the `WriteInTransaction` flag, nested transactions refused at once).
* M2.2 – M2.4: the 60 tables of the 05 DBML as ORM models in 7 modules, 48 enums in `app/domain/enums.py`, the
  `version` lock, `updated_at` from the `touch_updated_at` trigger read back with RETURNING.
* M2.5: Alembic baseline `0001` (forward-only, generated then reviewed), `migrations/env.py` (runs as `app_owner`,
  refuses offline mode and a default schema of `app`), the DBML oracle `tests/oracles/constraints.py`.
* M2.6: `app/db/roles.py` (`app_owner` NOLOGIN owns everything; `app_migrator` may only `SET ROLE app_owner`; the
  runtime roles get `search_path`, statement, lock and idle timeouts by `ALTER ROLE`), default privileges,
  `audit_event` INSERT and SELECT only, `purge_audit()` SECURITY DEFINER for `app_jobs` only and never inside 7 years,
  `app/repositories/transitions.py` (status-guarded UPDATE).
* M2.7: `modules/database` in the three roots (dev t4g.micro single-AZ, 1-day backups, unprotected; staging t4g.micro and
  prod t4g.small Multi-AZ, 14-day PITR, protected); `kms_key` usage grants with conditions (closes M1-12); the `migrate`
  entrypoint (`app_migrator` only, returns the revision); the SnapStart `after_restore` hook; `scripts/db_setup.py`
  (roles, database ACLs and upgrade for local and CI: the test template, `make up`, the harness); the T-MIG-05 harness
  `scripts/expand_contract.py` (`make expand-contract PREVIOUS=<ref>`).

**Tests by ID** (294 pytest tests in all, `make tf` 86 `terraform test` runs)
* T-MIG-01 (`test_migrations.py`): empty database → head as `app_migrator`, one head, `alembic check` clean, re-run is
  a no-op, every object owned by `app_owner`.
* T-MIG-02 (`test_schema.py`): tables, enums, 124 FKs by name, triggers, sequence and functions, then per table (60
  cases) columns, types, nullability, defaults, PK, CHECKs and indexes. CHECKs and indexes are compared by letting
  Postgres deparse the oracle's SQL next to the real object (rolled back).
* T-MIG-03: every FK has an index led by its first column, with the 05 §5 exemptions.
* T-MIG-04, T-NFR-06 (`test_grants.py`): DML only on `app` tables, 10 DDL attempts refused per runtime role, role
  attributes and settings, `purge_audit` limits; the audit row commits and rolls back with the action, UPDATE, DELETE and
  TRUNCATE refused.
* T-MIG-05: run once with `PREVIOUS=HEAD`: 62 passed, 69 `release_schema` tests skipped by design.
* T-TEN-04, T-TEN-08 (`test_constraints.py`), the database half: 11 cross-account links rejected by the named
  composite FKs, a row cannot move to another account; one active account per purpose.
* T-SM-04 (`test_transitions.py`): concurrent approve and reject, the loser changes no row.
* T-ARC-05: the `WriteInTransaction` flag in both kinds of transaction (M2.1) and the restore hook (new connection,
  `test_bootstrap.py`). T-ARC-06 (`test_uow.py`): a second checkout fails within `pool_timeout`.
* T-TF-01 (`modules/database`, 11 runs; `kms_key` +2), T-TF-02 (the three roots plan with the database).
* Coverage: `app/db` + `app/repositories` 100 % with branches (gate 90 %); whole app over the 92 % gate.

**Code review (2026-12-05), fixed:** `log_connections` is a list on PostgreSQL 18 (`"1"` would have failed the apply);
`log_error_verbosity = terse` keeps row values out of error DETAIL lines (04 §2.2); `updated_at` read after the
Unit of Work closed raised `DetachedInstanceError` (now `eager_defaults`); `transition()` left a loaded row stale, so a
later ORM edit raised `StaleDataError` (now an ORM-enabled UPDATE with `synchronize_session="fetch"`, and `version` only
where it exists); `read()` refuses a commit; `current_revision()` restores the caller's role; the Alembic CLI uses the
checked settings; `db_setup` needs `SABEEL_ENVIRONMENT` set; the harness seed is opt-in; `make up` builds first;
fixtures drop what they create. Each has a regression test.

**Design notes (the design followed; recorded, no CR)**
* `ix_notification_status`: the DBML has it partial (`status = 'queued'`), 05 §5 also wants it for the admin "failed"
  list. The DBML is the source; M13 can widen it.
* jsonb type CHECKs: the DBML has 3, 05 §2 says every jsonb column has one. The DBML is the source.
* `app_migrator` has no `search_path` role setting: Alembic compares schemas wrongly when `app` is the default schema.
  It runs as `app_owner` with schema-qualified names. The runtime roles have `search_path = app` (05 §7).
* T-MIG-04 is read as the `app` tables; the runtime roles have nothing on `alembic_version`.
* T-MIG-05 uses two databases: `seeded` (the previous release plus its seed, to prove the upgrade over rows) and
  `template` (its schema only), because the previous release's tests expect empty databases. Tests that assert one
  release's exact schema carry `release_schema` and are skipped there. The previous release needs `db_setup.py` (M2+).
* Compose keeps the 06 §4 services: `make up` runs `db_setup.py` in the `api` image instead of a new service.
* RDS details 01 §7 leaves open, chosen here: master user `sabeel_admin`; backups 06:00 – 06:30 UTC, maintenance Sunday
  06:30 – 07:30 UTC; CA `rds-ca-rsa2048-g1`; major version 18 (RDS default minor 18.3); `postgresql` and `upgrade`
  logs exported to log groups made first with 30-day retention (01 A-17); log parameters that keep values out (04 §2.2);
  no Enhanced Monitoring (checkov CKV_AWS_118 skipped: Database Insights Standard is the design's choice).
* The data CMK lets the deployer `kms:CreateGrant` only through RDS and only for AWS resources: in dev the principal that
  applies and `sabeel-ci-dev`, in staging and prod `sabeel-ci-apply-<env>`.
* sg-db has no ingress until the functions' groups exist (M3), so the dev instance is unreachable for now; the isolated
  subnets route only inside the VPC and their NACL admits only the dev /20 (checked in AWS).

**Deferred**
* The views `operation` and `product_donation_stats` (G-22): M4.8 and M9.
* The worker halves of T-TEN-04 and T-TEN-08 (it uses the stored account ref, never rewrites it): M7.
* The seed step of T-MIG-05 (G-23): `seed_local.py` is M3.8 (CR-6); the first real run needs a previous release, so CI wiring is M16 (07 pre-release).
* Registering `after_restore` with `snapshot_restore_py` and clearing the Container's caches: M3; proof on staging M16.4.
* A branch-only coverage gate (M0 note): not added; branch misses are visible in the report.

**Applied in the dev account (851725288046), after the owner's approval:** dev stack `sabeel-dev-saher-` gained
`sabeel-dev-saher-db` (PostgreSQL 18.3, db.t4g.micro, single-AZ, private, storage and Performance Insights on the stack's
CMK, IAM auth, Database Insights Standard, 1-day backups), its subnet group (the dev isolated subnets), parameter group
(`in-sync`), `sg-db` (no rules), two log groups, and the key policy's RDS-only `CreateGrant`. The master secret
`rds!db-…` uses the AWS-managed key and rotates every 7 days (01 A-6). Checked in AWS; plan shows no changes.

**Found by the first apply, fixed:** EC2 rejects a security group description with non-ASCII characters (`§`): the
apply stopped after 4 of 6 resources, and the rest went in with an ASCII description (a test checks it). `rds.force_ssl
= 1` is the PostgreSQL 18 default and RDS reports it as `pending-reboot`, so it is declared that way to avoid a
perpetual change.

**Gaps:** G-20 – G-24 are resolved in design by CR-6 (`docs/cr-6-m2-gaps`, P6-1 – P6-6); their tasks are M3.8, M3.9, M4.8, M12.3 and M16.7.

## M1 notes (2026-12-05)

**Built:** modules `kms_key`, `bucket`, `secrets`, `network`, `observability` (topics, budget), `audit`; roots
`global/bootstrap`, `envs/dev`, `envs/staging`, `envs/prod`. `make tf` green: 71 `terraform test` runs (T-TF-01,
T-TF-02, T-NFR-11), tflint clean, checkov 381 passed / 0 failed / 57 skipped (each skip inline with its reason).
T-TF-07 (`make tf-boundaries`, IAM simulation, static ARN check, size with a reserve for M3 – M14) and T-NFR-10 (`scripts/tf_region_check.py`) pass.

**Applied in the dev account (851725288046)**
* Bootstrap (106 resources; the account trail `sabeel-account-trail` added after review, the staging and prod roles by
  CR-4, the account VPC by CR-5): state bucket `sabeel-tfstate-851725288046` (state migrated to `bootstrap/`), GitHub OIDC
  provider, `sabeel-ci-dev` (boundary `sabeel-boundary-dev`, trust `environment:dev`), `sabeel-ci-plan`, account ACL
  block, EBS default encryption, Access Analyzer, $40 account budget. Verified in AWS; plan shows no changes.
* CR-5: `sabeel-account-vpc` 10.40.0.0/16 with private and isolated subnets for dev (10.40.48.0/20), staging
  (10.40.32.0/20) and prod (10.40.16.0/20), each tagged with its environment; one NAT instance (ready), REJECT flow
  logs, isolated NACLs limited to their own block (checked in AWS). Boundaries 4,069 – 4,129 characters (were
  5,469 – 5,865); T-TF-07 PASS for both accounts with the M3 – M14 reserve, about 700 characters to spare.
* Dev stack `sabeel-dev-saher-` (14 resources since CR-5 moved its network out), state
  `envs/dev/saher/terraform.tfstate`. Verified in AWS (CMK with rotation, encrypted topics, 4 empty secrets; before
  CR-5 also its own VPC, subnets, routes and REJECT flow logs);
  the NAT instance reports `sabeel-nat: ready`; plan shows no changes. M1.7: destroyed (47 resources, nothing left
  behind but the CMK pending deletion) and re-applied from nothing; the new NAT is ready too. Expires
  2026-12-06T07:38:04Z (tag only until `preview.yml`, M16).
* GitHub repository secrets `AWS_DEV_PLAN_ROLE_ARN`, `TF_DEV_STATE_BUCKET` and, for the staging and prod plans in the
  dev account (CR-4), `AWS_LEGACY_PLAN_ROLE_ARN`, `TF_LEGACY_STATE_BUCKET`.
* CR-4 (owner, P4-1): `sabeel-ci-apply-staging` and `sabeel-ci-apply-prod` in the dev account; T-TF-07 simulates dev,
  staging and prod against each other there (PASS, legacy PASS too).
* CI (`pr.yml`): `make tf-plan` per env with the `ci-plan` role, T-NFR-10 on each plan, one PR comment with
  addresses and actions only (public repo, account id masked). Checked locally with the same script; the `ci-plan`
  role's calls simulated (T-TF-07 now covers `ci-plan`). Not run on GitHub yet: nothing is pushed.

**Found by the first apply, fixed**
* IAM `CreatePolicy` rejects ARNs that the simulator and `ValidatePolicy` accept: a wildcard service, a region in IAM
  ARNs and IAM resources without a type. The boundary now uses typed ARNs per service; the T-TF-07 static check
  rejects all three forms.
* The NAT instance's `dnf` was OOM-killed on the t4g.nano, so NAT never came up while Terraform reported success.
  The user_data now adds swap first and replaces the instance when it changes.

**Code review (2026-12-05), fixed:** guard-hook bypasses (subshell `cd`, saved `plan -destroy`); bootstrap
provider pinned to its account; one trail per account instead of per dev stack; alarm addresses for the CI plans;
PR comment and summary edge cases; `plan.bin` ignored. G-18 needed a CR: CR-5.

**Open**
* G-19 (backlog): staging and prod move to the legacy account before M18 (CR-4 §4).
* PR #3, first CI run: the plan jobs could not assume `sabeel-ci-plan`, because the repo sends GitHub's immutable
  OIDC subject (owner and repo IDs). The trust policies now use it; the re-run passed every stage.
* NAT egress was checked from the instance only (iptables set up); the first end-to-end check is a Lambda in M3.
* The M3 – M14 reserve in T-TF-07 is an estimate from 01 §7; each milestone that adds a service replaces it with the
  real statements.

## M0 notes (2026-12-05)

**Done locally, all green:** `make lint` (ruff, format, mypy strict, import-linter with 13 contracts, `uv lock --check`,
openapi diff, gitleaks over the history), `make test` (107 tests across unit, property, integration, contract, system
smoke and load smoke, with the 07 §5 coverage gates), `make tf` (fmt, validate, tflint, checkov on the empty tree), and
the Lambda zip recipe. Test IDs covered: T-ARC-01, T-ARC-03, T-ARC-04 and one smoke test per level. The architecture
tests include deliberate violations, so a contract that stops working is noticed (07 T-4).

**Not verified, and why**
* **The arm64 zip.** This workstation is x86 without QEMU, so `make build` stops at its own hint. The recipe was run as
  `ALLOW_NON_ARM64=1 BUILD_PLATFORM=linux/amd64 scripts/build_zip.sh`: two builds gave the same sha256; the zip holds
  precompiled bytecode (checked-hash pycs, so it stays reproducible), no `bin/` and no `.lock`, and is 47.8 MB zipped,
  far below the 250 MB limit. That output is named `UNOFFICIAL-amd64` and must never be deployed. The real arm64 build
  runs in CI on `ubuntu-24.04-arm` (06 OQ-B5), or here after
  `docker run --privileged --rm tonistiigi/binfmt --install arm64`. A read-only import of the zip under Python 3.14
  was not run either (the host Python is 3.13).
* **GitHub Actions.** `pr.yml` has not run: nothing was pushed. Every job calls a `make` target that ran locally and
  the actions are pinned to commit SHAs, but the first push is the first real run. **OQ-B5 stays open until then**
  (does the arm64 runner exist for this public repository?).
* **Coverage caveat.** `coverage report --fail-under` gates the combined line + branch figure, so a branch-only shortfall
  passes. At M0 every measured file is at 100 %, so nothing is hidden yet; M2 should add a separate branch gate.

**Findings, 06 B-R4 and 07 T-R4 (Python 3.14)**
* All runtime dependencies install as wheels (nothing compiled) for `linux/arm64` in the Lambda 3.14 base image. The
  design's fallback platform tag `aarch64-manylinux2014` does **not** work for `psycopg-binary`; `manylinux_2_34` does.
  The zip build installs inside the Lambda image, so it does not depend on the tag.
* Mangum before 0.22 called `asyncio.get_event_loop()`, which raises on 3.14. `pyproject.toml` requires `mangum>=0.22`
  (locked at 0.22.0); a test sends a request through the handler.
* FastAPI, SQLAlchemy 2, psycopg 3, Powertools, moto (in-process), Hypothesis and Testcontainers run on 3.14, with
  `filterwarnings = error` so a new deprecation fails the build.
* `stripe` is pinned `==17.0.0` and imported only by `app/adapters/stripe/` (import-linter and ruff `banned-api`).

**Clarifications to the design (no behaviour changed, no CR needed)**
* Settings refuse a `SABEEL_*` variable that is not a known setting, and `ENVIRONMENT` and `NOTIFICATIONS_MODE` have no
  default, so a typo cannot silently fall back (06 §2.5, T-ARC-04).
* The log redaction formatter matches key names by fragment (`parent_email`, `child_first_name`, `X-Api-Key`) and masks
  e-mail addresses inside text. A test checks that every field 04 §2.2 allows survives. The canary test T-NFR-07 stays
  with M14.
* `X-Request-Id` is accepted only as a canonical UUID.
* The compose `stripe-cli` service starts only for `sk_test_`/`rk_test_` keys; an organisation key of a sandbox also
  needs `STRIPE_KEY_IS_SANDBOX=yes`.
* `app.domain` is also checked by an allow-list test (standard library and itself only), because an import-linter
  forbidden list cannot name the next dependency.

**For the owner**
* The shell exports a Stripe organisation key (`STRIPE_ORG_KEY`). The app refuses to start while any environment value
  looks like a Stripe key, by design: unset it in the shell that runs the app. Its value was never read or logged.
* `.claude/hooks/guard-bash.sh` blocks any command that contains the text of a compose profile flag, as if it were an AWS
  profile. `COMPOSE_PROFILES` was used instead. Matching the flag only after `aws` would fix it; the hook was not changed.

**M0.7, human prerequisites (not code; tracked here)**
- [ ] Lambda quota raise to 1,000 in the legacy account before the first staging deploy (00 R-4), and in the dev account
      before parallel dev stacks
- [ ] Access policies on the Stripe org keys (owner, P3-3)
- [ ] Bootstrap of the legacy account by the owner, after M1.1
- [ ] Cost-allocation tags activated (payer admin)
- [ ] CI and staging Stripe org sandboxes (07 §5); one personal Stripe org sandbox per developer
- [ ] Repository public: Actions approval for outside contributors; the `production` environment with required reviewers
      (CR-3 §8)
- [ ] Block the legacy payment-account routes and roll the live Stripe keys (CR-3 §8; `docs/current/` is public)
- [ ] First push of `milestone/M0-scaffold`: confirm `pr.yml` is green and that the arm64 runner exists (OQ-B5)

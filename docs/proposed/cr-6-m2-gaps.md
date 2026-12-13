# CR-6: Gaps found in M2 (roles on RDS, CI and RDS, restore, seed data, operations)

**Date:** 2026-12-13. **Status:** accepted by the owner (P6-1 – P6-6). Nothing applied yet; the tasks are in the backlog.
**Why:** M2 found five gaps (backlog G-20 – G-24) that the binding docs leave open: nothing creates the database roles
on RDS, the CI boundaries cannot create a database, a human cannot restore it with the data CMK, `seed_local.py` has no
task, and the `operation` view leaves two details open.

## 1. Owner answers

| ID | Gap | Question | Answer |
|---|---|---|---|
| P6-1 | G-20 | Who creates the roles of 05 §7 on RDS? | **The `migrate` function**, on every run, before it upgrades |
| P6-2 | G-21 | How do the CI boundaries allow RDS? | **Names plus a tag**: RDS and its log groups by name, the RDS-managed secret by the `Environment` tag RDS copies onto it |
| P6-3 | G-24 | Who may restore the database with the data CMK? | **The break-glass role**, added to the key policy's RDS-only grant statement |
| P6-4 | G-23 | When does `seed_local.py` get written? | **In M3, then extended per milestone**: each milestone that adds tables adds their seed data |
| P6-5 | G-22 | What does a `paused` outbox row show as an operation? | **`queued`** |
| P6-6 | G-22 | Where is `resource_url` built? | **In the API route**, from the view's `aggregate_type` and `aggregate_id` |

## 2. Design

### 2.1 Database roles on RDS (G-20, P6-1)

| Area | Before | Now |
|---|---|---|
| Role setup | Not specified for RDS; `scripts/db_setup.py` (M2) does local and CI with passwords | `migrate` runs, in order: (1) read the master secret (`rds!db-…`) and connect as the master user with TLS `verify-full`; (2) `cluster_sql` (`app/db/roles.py`): create the roles of 05 §7 if missing, grant `rds_iam` to the four login roles, set their timeouts, and give the master user `SET` on `app_owner` (PostgreSQL 16+: the master holds `ADMIN` on roles it creates); (3) `database_sql`: schema owned by `app_owner`, default privileges; (4) disconnect, connect as `app_migrator` over IAM, `alembic upgrade head`. Steps 2 – 3 are idempotent, so every run repeats them and a new database needs no manual step |
| Login roles | IAM-authenticated (A-6) | Unchanged. No password is ever set on them on RDS |
| Master user | Break-glass only | Used by `migrate` for steps 1 – 3 and by the break-glass role. It never gets `rds_iam`, which would end its password login. The secret is read on each run, not cached, so the 7-day rotation needs no restart |
| `migrate` role | `rds-db:connect` as `app_migrator` | Adds `secretsmanager:GetSecretValue` on its database's master secret only (by ARN, from the database module's output). The secret uses the AWS-managed key, so no KMS grant is needed |
| Master secret readers | Break-glass role only | `migrate` role and the break-glass role. If the RDS-managed secret does not accept a resource policy, IAM alone limits it; checked in M3.7 |

**Trade-off accepted.** The `migrate` role can act as `rds_superuser`, not only as `app_migrator`. It is invoked only
by CI (A-7), and no runtime role can read the secret. The alternative, a separate `db-bootstrap` function, kept the DDL
and the admin rights apart at the cost of a second function and deploy step.

### 2.2 CI boundaries and RDS (G-21, P6-2)

`ci-apply-<env>` and `ci-dev` boundaries add (RDS by name, as CR-5 planned):

| Statement | Actions | Resources / condition |
|---|---|---|
| RDS | `rds:*` | `arn:aws:rds:us-east-1:<acct>:*:sabeel-<env>-*` (instance, subnet group, parameter group, snapshots) |
| RDS logs | `logs:*` that the RDS log exports need | `arn:aws:logs:us-east-1:<acct>:log-group:/aws/rds/instance/sabeel-<env>-*` |
| Managed master secret | `secretsmanager:CreateSecret`, `TagResource` and the other actions RDS documents for managed master passwords | `arn:aws:secretsmanager:us-east-1:<acct>:secret:rds!*` with `aws:RequestTag/Environment = <env>` on create; `aws:ResourceTag/Environment = <env>` on the rest. RDS copies the instance tags onto the secret (seen in the dev apply, M2), so an environment can touch only its own |

T-TF-07 checks the real statements against the size limit. The first CI apply of a root with `module "database"`
(`preview.yml` or staging, M16) proves them; a failure there is a CR, not a widened boundary.

### 2.3 Restore with the data CMK (G-24, P6-3)

| Area | Before | Now |
|---|---|---|
| CMK key policy, `CreateGrant` | Deploy roles only, with `kms:ViaService = rds` and `kms:GrantIsForAWSResource` | Also the break-glass role, in the same statement and with the same conditions. Its ARN is the root variable `break_glass_role_arn` (`null` in dev, where the developer is already a deployer) |
| PITR restore | Not specified | The break-glass role restores into a new instance from the console or CLI; Terraform then adopts it. The steps (restore, swap names or import, re-run `migrate`) are in the M12.3 runbook and its quarterly drill |

### 2.4 Seed data (G-23, P6-4)

`scripts/seed_local.py --dsn <dsn>` writes synthetic data with the test factories (07 §2, no real PII). It is written
in M3 for the tables M2 and M3 use. Every later milestone that adds tables adds their seed data; that is part of its
definition of done. T-MIG-05 seeds the previous release with it (`make expand-contract PREVIOUS=<ref> SEED=--seed`).

### 2.5 The `operation` view (G-22, P6-5, P6-6)

| Outbox status | Operation `status` |
|---|---|
| `pending`, `paused` | `queued` |
| `sending` | `running` |
| `done` | `succeeded` |
| `dead` | `failed` (with a `problem`) |

The view exposes `aggregate_type` and `aggregate_id`. `GET /v1/operations/{id}` builds `resource_url` from them in
the route, with a map from aggregate type to path, so URLs stay out of SQL. A type with no map entry fails a unit test.
The view is added in M4; `product_donation_stats` stays with M9 (DM-13).

## 3. Edits

01 A-6, §8.1 (`migrate`, `ci-apply`, `ci-dev`, Humans rows), §8.2 (master secret), §8.3 (CMK key policy); 00 ADR-14
secrets table; 02 C-10; 05 §1 (`operation`), §4 (`outbox.aggregate_*`); 07 T-MIG-05;
backlog M3, M4, M12, M16 tasks. The binding text points here where it says otherwise.

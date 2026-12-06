# CR-3: Environments and Phase 3 gaps

**Date:** 2026-12-05. **Status:** accepted by the owner (P3-1 – P3-12). Nothing is open.
**Why:** the Phase 3 setup found 13 gaps between the design and the new repo
([../build/backlog.md](../build/backlog.md) §Gaps, G-1 – G-13). This change request records the owner's answers and
the design changes they cause. The binding docs (00 – 09) were edited to match. §6 lists every edit.

## 1. Owner answers (P3-n)

These are recorded here because `../current/` is reference only in Phase 3 (CLAUDE.md). They continue the P2-n
answers of `../current/08-answers.md`.

| ID | Question | Answer | Gap |
|---|---|---|---|
| P3-1 | Is a cloud environment wanted besides staging and prod, so developers can test before merging? | **Yes.** Four environments: local, an on-demand stack per developer in the dev account, one shared staging and prod (§2). This replaces P2-21 ("no Dev environment"). | G-1 |
| P3-2 | Are staging and prod changed only through CI? | **Yes.** No workstation touches the legacy (prod) account. The owner applies the account bootstrap there once (§2.3). | G-9 |
| P3-3 | Can access policies be attached to org keys (00 OQ-6)? | **Yes.** They can be configured on the Stripe organization; the owner configures them. The R-14 fallback is not needed. | G-10 |
| P3-4 | How many accounts does the CI org sandbox hold? | **4 for now:** the 3 app accounts plus 1 unregistered. The number grows when app accounts are added (FR-15). | G-5 |
| P3-5 | What happens to the old experiments in the dev account? | They will be deleted before this system is deployed there. Terraform never adopts or imports them, and name clashes with them are not a concern. | G-13 |
| P3-6 | Which repo is the system built in? | **This repo (Sabeel-V2).** The old repo (`~/Public/Projects/Sabeel`, `SabeelTech/Sabeel`) is reference only. | G-7 |
| P3-7 | G-3, G-4, G-6, G-8, G-12 | The recommended resolutions are accepted (§4, §5). | G-3, G-4, G-6, G-8, G-12 |
| P3-8 | The test fixtures assume two schools. Rewrite them or drop the checks? | **Rewrite** around the 3 Stripe accounts: `three_accounts`, `other-accounts-untouched`, accounts by purpose (07 §2, T-FR-24, T-CON-09). | G-2 |
| P3-9 | The dev account is a personal, standalone AWS account outside the Sabeel Organization. Keep it? | **Keep it for now.** Developers use it only through `preview.yml`. Moving later means redoing the dev bootstrap; dev stacks are disposable. | G-14 |
| P3-10 | Where does the repo live? | **`github.com/Saher-Anwar/Sabeel-V2`**, private, under a personal GitHub account. The OIDC trust policies name this repo. | G-15 |
| P3-12 | How does the manual approval before prod work (ADR-09)? | **The repo is public**, so the GitHub environment `production` uses required reviewers as designed. The owner may make the repo private later; on GitHub Free, Pro or Team the gate then stops working and needs a new decision (a CR) before the next prod deploy. Secrets stay in GitHub secrets and Secrets Manager, never in the repo. | G-15 |
| P3-11 | Who deletes the old experiments in the dev account? | **Claude, without asking, everything except the `Bill_Watch` alarm.** Done 2026-12-05 (§2.6). | G-16 |

## 2. Environments (G-1, G-9, G-11)

| Environment | Where | Who changes it | Used for |
|---|---|---|---|
| **Local** | Each developer's machine: Docker Compose, PostgreSQL 18, the developer's personal Stripe org sandbox and the Stripe CLI, AWS faked by moto (ADR-03) | The developer | Day-to-day work. CI runs the same tests on every pull request. |
| **Dev** (on-demand, one per developer) | Dev AWS account, us-east-1, names `sabeel-dev-<name>-` | The developer, through the `preview.yml` workflow (or a local apply by the account owner) | Testing a branch that changes AWS-only parts (Cognito, SES, IAM, VPC, Lambda packaging, the Stripe destination, Terraform) before merging |
| **Staging** | Legacy AWS account, always on (unchanged, ADR-09) | CI only, on every merge to `main` | Sys-S tests on the deployed stack |
| **Prod** | Legacy AWS account (unchanged, ADR-09) | CI only, after a manual approval | Live |

A change goes **local → pull request (CI) → dev stack if needed → merge → staging → approval → prod**.

### 2.1 Dev stacks

| Topic | Rule |
|---|---|
| Account | The dev AWS account (851725288046), reached with the AWS CLI `default` profile. It is the only account in its own AWS Organization. It is **not** part of the Sabeel Organization, so the Sabeel credits do not cover it. Kept for now (P3-9) |
| Terraform | Root `infra/envs/dev/`, the same modules as staging and prod with smaller settings. Variable `name` is the developer's handle (lowercase letters, 2–12 characters). State lives in the dev account's own state bucket (dev bootstrap, §2.3) under the key `envs/dev/<name>/terraform.tfstate` |
| Names and tags | `sabeel-dev-<name>-` prefix; tags `Environment=dev`, `Owner=<name>`, `ExpiresAt=<UTC time>` |
| Lifetime | Created and destroyed by `preview.yml` (`workflow_dispatch`: branch, name, action). An hourly job in the same workflow destroys every stack whose `ExpiresAt` has passed, **8 hours** after creation by default |
| Parallel use | One stack per developer; stacks of different developers may run at the same time, because each uses its owner's own Stripe sandbox |
| Stripe | The developer's personal org sandbox (the one used locally, ADR-03), registered in the stack's registry. The stack's org event destination points at the stack's API URL. If the destination cannot be set by API (07 OQ-T3), the runbook makes re-pointing it a manual step |
| Database | RDS PostgreSQL 18 t4g.micro, single-AZ, `deletion_protection = false`, `skip_final_snapshot = true`, 1-day backups. `prevent_destroy` cannot take a variable, so the `database`, `bucket` and `kms_key` modules pick a protected or unprotected resource with a `protect` flag, false only in dev (01 §10). Synthetic data only, never a copy of prod data |
| Network | The dev block 10.40.48.0/20 of the dev account's VPC, shared by all dev stacks, and its t4g.nano NAT instance (CR-5; was a VPC per stack) |
| Lambda | Same zip. No SnapStart and **no reserved concurrency** (works with the dev account's quota of 10, §2.4) |
| API | HTTP API on its default `execute-api` URL: no custom domain, no ACM certificate, no DNS record |
| Cognito | Own pool. No migrate-user trigger (the dev account has no legacy pool) |
| Email | SES in the dev account stays in the SES sandbox: it sends only to verified developer addresses |
| Observability | Alarms are created so their wiring is tested, with no SNS subscriptions. Log retention 3 days. One AWS Budget for the dev account |
| KMS | One key per stack, 7-day deletion window |
| Access | Developers need no AWS credentials of their own: `preview.yml` uses a `ci-dev` OIDC role in the dev account. Its permissions boundary limits it to `sabeel-dev-*` resources (CR-5: the nightly tests use `sabeel-dev-tftest-`) |
| Cost | About $0.044 per running hour per stack (08 §1 Dev column ÷ 730 h). At 3 developers × 20 h a week, about **$13/month** |

### 2.2 Staging and prod (G-9)

ADR-09 is unchanged. Only GitHub Actions, through OIDC roles, runs `plan` or `apply` for staging and prod.
Workstations run `plan` and `apply` only for dev. Prod data never leaves the legacy account.

### 2.3 One-time bootstraps

| Account | Who | What |
|---|---|---|
| Legacy (prod) account | **The owner**, as an admin, once | `infra/global/bootstrap` (01 §10): state bucket, GitHub OIDC provider, `ci-plan`, `ci-apply-staging` and `ci-apply-prod` roles with their boundaries, and the account settings |
| Dev account | The account owner or Claude, from the `default` profile | The same module with `environment = "dev"`: a state bucket for the dev account, GitHub OIDC provider, `ci-dev` role and boundary, and the dev account's one CloudTrail trail `sabeel-account-trail` (01 A-12; dev stacks have none, 5 trails per Region at most) |

### 2.4 Lambda quotas (G-11)

| Account | Quota today | Action |
|---|---|---|
| Dev | 10 | Dev stacks reserve no concurrency, so they run within 10 (one or two stacks at a time at test traffic). Raising it to 1,000 is requested before dev stacks are used in parallel (owner action, or Claude with the owner's approval) |
| Legacy | 10 | Raise to 1,000 before the first staging deploy (00 R-4, unchanged; owner action) |

### 2.5 Terraform apply tests

The nightly apply tests (07 T-TF-05) run in the **dev account** with the `ci-dev` role, under the throwaway
`sabeel-dev-tftest-` prefix (CR-5). The prod account then holds no throwaway resources. T-TF-07, the boundary simulation of the
staging role, stays as it is: `iam simulate-principal-policy` writes nothing.

### 2.6 Dev account clean-up (G-13, G-16)

On 2026-12-05 every leftover in the dev account was deleted (P3-11):
- the SAM bootstrap stack and its versioned bucket, `dev-sabeel-content` and the Elastic Beanstalk bucket;
- 5 Lambda functions, 2 REST APIs (`ProjectLauncherAPI` in us-east-1, `TheDarkPapa` in us-east-2), a Step Functions
  state machine, an EventBridge schedule, API destination and connection (with its managed secret);
- 2 SNS topics, the Elastic Beanstalk application, 68 log groups;
- 19 IAM roles, 1 instance profile and 18 customer-managed policies.

Kept: the `Bill_Watch` alarm, the IAM users, the billing payment method and AWS service-linked roles. A re-check of
all regions found nothing else. `Bill_Watch` sends to `Default_CloudWatch_Alarms_Topic`, which does not exist, so the
alarm currently notifies nobody.

## 3. Repo (G-7)

This is a new repo (P3-6). The parts of ADR-10, 06 §1 and 08 P2-46 / 06 OQ-B4 that assume the old repo (branch
`sabeel-v2`, removal of the legacy top-level files) do not apply. Branches follow CLAUDE.md: `milestone/<id>-<name>`
for build work and `docs/<cr>-<name>` for design changes, both from `main` and merged by pull request.

## 4. Consistency fixes (G-3, G-4, G-5, G-6)

| Gap | Fix |
|---|---|
| G-3 | **11 public routes.** The list in 02 §2 (route classes) is the oracle for T-AUZ-05. 09 §5 and the 07 "Requests" note said 9 and are fixed. The 9 in 10-review-log C-10 is history and stays |
| G-4 | **11 routes wait on Stripe** (02 API-R2; the 11th is the membership withdraw, 08 P2-44). NFR-26 in `../current/07-requirements.md` still says 10. It is read as 11; `../current/` is not edited |
| G-5 | The CI org sandbox has 4 accounts (P3-4). T-STR-28 now names the 4th account |
| G-6 | The DBML has **60 tables** (counted 2026-12-05). The 58 in the 10-review-log validation of 2026-11-15 predates `ops_alert` (08 P2-12) and `role_program_scope` (08 P2-42). T-MIG-02 now also checks the migrated schema against the DBML table by table, so no test relies on a count |

## 5. Requirements traceability (G-8)

| Requirement | Now cited by |
|---|---|
| NFR-11 email volume | New T-NFR-17: SES sending quota and send rate per account checked against 04 §1 volumes (observation) |
| NFR-12 consistency | T-OBX-01, T-OBX-03, T-CON-01 |
| NFR-15 `dependants` migrated once | New T-MIG-11: the ETL loads each legacy dependant once; a second run adds no row |
| NFR-27 one Stripe organization | T-FR-23 (`not_in_org`) |
| NFR-31 emails in English and Arabic | T-FR-26 |

NFR-1, NFR-3, NFR-6, NFR-9 and NFR-16 describe the current system or the load profile and stay untested on purpose.
G-12 (the Security, Migration and runbook docs) stays as planned in milestone M12.

## 6. Edits made by this CR

| Doc | Change |
|---|---|
| 00 | Header line; ADR-09 (dev stacks); ADR-10 (new repo); R-4 (dev account quota); OQ-6 resolved (P3-3); Decisions summary row 9 |
| 01 | §8.1 `ci-dev` role; §10: `envs/dev/`, `environment` values, state key, data protection (`protect` flag), CI and nightly rows |
| 06 | §1 repo note; `ENVIRONMENT` values; CI stage 3 and the preview workflow |
| 07 | §2 fixtures and factories (three accounts); T-FR-24, T-CON-09 (G-2); T-STR-28 (4th account); T-TF-02 (`dev`); T-TF-05 (dev account); G-8 citations; T-MIG-02 (DBML tables); new T-MIG-11, T-NFR-17; environment table; the "Requests" note on public routes |
| 08 | Dev note, combined row, savings row and OQ 3 (P3-1) |
| 09 | Public route count; build order M1 (no legacy removal); envs row |
| README | This CR listed |
| CLAUDE.md, `.claude/hooks/guard-bash.sh` | Dev path `infra/envs/dev/`; dev-only local plan and apply; docs branches |
| `../build/backlog.md`, `../build/progress.md` | Gaps closed, new tasks, M1 unblocked |

## 7. Still open

Q-1 to Q-5 were answered as P3-8 to P3-12. Nothing is open.

**Risk noted with P3-12:** `docs/current/` (Phase 1) describes weaknesses of the legacy system, which stays live until
cutover. These include the unauthenticated routes that return live Stripe keys (ARC-1, STR-1) and the live API
address. With the repo public, anyone can read them. Owner actions 6 and 7 below address it.

## 8. Owner actions

1. Configure the access policies on the Stripe org keys (P3-3).
2. Raise the legacy account's Lambda quota to 1,000 before the first staging deploy (00 R-4).
3. Apply `infra/global/bootstrap` once in the legacy account when M1 has built it (§2.3).
4. Raise, or approve raising, the dev account's Lambda quota (§2.4).
5. Optional: point `Bill_Watch` at an SNS topic with your email, or it stays silent (§2.6).
6. Block the legacy routes `GET /v1/payment-accounts` and `GET /v1/payment-account/{accountName}`, then roll the three
   live Stripe secret keys and webhook secrets and check the Stripe logs (risk under §7).
7. While the repo is public: in the repo's Actions settings, require approval before workflows from outside
   contributors run, and create the `production` environment with required reviewers.

# CR-4: Staging and prod in the dev account, for now

**Date:** 2026-12-05. **Status:** accepted by the owner (P4-1). **Temporary:** reverted by the move in §4.
**Why:** the staging and prod plans (M1.7, CI stage 3) need a bootstrapped account, and the legacy account has none yet.

## 1. Owner answer

| ID | Question | Answer |
|---|---|---|
| P4-1 | Where do staging and prod run until the legacy account is bootstrapped? | **In the dev account (851725288046).** "Assume that the current AWS account is the actual account for staging and prod. We will change that later." This overrides CR-3 §2 (staging and prod in the legacy account) until §4 is done. |

## 2. What changes

| Area | Change |
|---|---|
| Dev bootstrap | `hosts_staging_prod = true` (default): the dev account also gets `sabeel-ci-apply-staging` and `sabeel-ci-apply-prod` with their boundaries and guards. Same names, trust (`environment:staging`, `environment:production`) and boundaries as in the legacy account (01 §8.1) |
| `envs/staging`, `envs/prod` | The provider allows only the dev account (it forbade it before). State: `envs/staging/` and `envs/prod/` in `sabeel-tfstate-851725288046` |
| Account trail | `sabeel-account-trail` of the dev bootstrap covers staging and prod, so prod's `create_account_trail` is `false` (01 A-12: one trail per account) |
| CI plans | GitHub secrets `AWS_LEGACY_PLAN_ROLE_ARN` and `TF_LEGACY_STATE_BUCKET` hold the dev account's `sabeel-ci-plan` role and state bucket |
| T-TF-07 | `--account dev` simulates dev, staging and prod against each other in one account |

**Unchanged:** staging and prod are applied by CI only, prod after the `production` approval (CR-3 P3-2, ADR-09); the
guard hook still blocks local applies outside `infra/envs/dev` and the bootstrap. The environments stay isolated by
name and `Environment` tag, as staging and prod already were in the shared legacy account (08 P2-25).

## 3. Limits while this holds

* **No real data.** Developers are admins in the dev account (CR-3 P3-9). Prod holds synthetic data only until §4.
* **The move comes before the cutover (M18).** The `auth-triggers` migration reads the legacy Cognito pool in its own
  account, and Amplify stays there (08 P2-25, 01 §8.1).
* **Budget.** The dev account's $40 budget (CR-3 §2.1) covers the whole account; a staging or prod apply (M16) needs a
  higher limit first (08 §1: prod about $127, staging about $36 a month).
* **Quotas.** Staging and prod share the dev account's Lambda concurrency (M0.7) and its 5 VPCs per Region.

## 4. The move to the legacy account

More than a profile change: AWS resources cannot change accounts, so whatever was applied here is rebuilt there.

1. The owner bootstraps the legacy account (`environment = "legacy"`, infra/README.md).
2. CI destroys anything staging or prod applied in the dev account (their state is in the dev bucket).
3. Dev bootstrap: `hosts_staging_prod = false`, applied; that removes the two roles here.
4. `envs/staging`, `envs/prod` providers forbid the dev account again; prod's `create_account_trail = true`.
5. The two GitHub secrets get the legacy account's values; the first CI plan there shows the full create.

Tracked as backlog G-19.

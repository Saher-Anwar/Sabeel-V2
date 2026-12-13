- Stripe MCP (plugin:stripe:stripe) is connected via OAuth to SANDBOX accounts only. Use it for inspecting and setting up sandbox data (products, prices, test customers, checking events). If any MCP response shows livemode: true, stop and tell me.

# Phase 3: Implementation

This repo implements the system designed in `docs/proposed/`. The old system lives in a separate repo and is not part of this one.

## The design is binding

- Binding docs: `docs/proposed/00-decisions.md`, `01-architecture.md`, `02-api.md`, `03-stripe.md`,
  `04-notifications-observability.md`, `05-data-model.md` + `05-data-model.dbml`, `06-backend-structure.md`,
  `07-testing.md`, `09-plan.md`, and the change requests (`cr-3-environments.md`, `cr-4-staging-prod-in-dev-account.md`, `cr-5-one-vpc-per-account.md`, `cr-6-m2-gaps.md`, `cr-7-m3-gaps.md`). Names follow 00 "Canonical names".
- `docs/current/` describes the OLD system. Use it as reference only, never as a spec.
- **If the code needs to differ from the design, STOP and say so.** Change the design first (a change request
  recorded in `docs/proposed/`, like CR-1/CR-2 or `cr-3-environments.md`), then the code. Open design gaps are listed in `docs/build/backlog.md` §Gaps.
- Plan and status: `docs/build/backlog.md` (milestones, tasks, test IDs) and `docs/build/progress.md`.

## Test-first

- Write the tests from `07-testing.md` before or together with the code. Put the Test ID in the test name or
  a marker (e.g. `test_t_con_01_parallel_enrolments_respect_capacity` or `@pytest.mark.tid("T-CON-01")`).
- A task is done only when: its tests pass, lint and type checks pass (ruff, mypy strict, import-linter,
  tflint/checkov for Terraform), and the coverage targets of 07 §5 for that area are met.
- Tests use real PostgreSQL 18 (Testcontainers); never mock the database (07 T-2).

## AWS

- Use only the `default` profile, which is the **DEV account (851725288046)**. Never use another profile.
  A PreToolUse hook (`.claude/hooks/guard-bash.sh`) and deny rules in `.claude/settings.json` enforce this.
- Environments (CR-3): local Docker, on-demand dev stacks `sabeel-dev-<name>-` in the dev account, one shared
  staging and prod. Staging and prod live in the legacy (production) account; until it is bootstrapped they use
  the dev account (`cr-4-staging-prod-in-dev-account.md`).
- Terraform: `plan`, `apply` and `destroy` locally only for dev, in `infra/envs/dev/`; also `plan` and `apply` (never
  `destroy`) of the dev account's bootstrap, `infra/global/bootstrap` with `environment = "dev"` (CR-3 §2.3).
  Staging and production are planned and changed only by CI (GitHub Actions + OIDC), prod after human approval, never from a workstation.
- The production account is the one documented in `docs/current/` (`0062****3945`). Never touch it.

## Stripe

- Sandbox/test mode only. Never use live keys (`sk_live_`, `rk_live_`, `pk_live_`, or org keys in live mode).
- Stripe is reached only through `app/adapters/stripe/` with org keys + `Stripe-Context` (ADR-06, 06 §2.4).

## Secrets

- No secrets in code, logs, tests, fixtures, docs or commits. `.env*` files (except `.env.example`) and
  `.claude/settings.local.json` are git-ignored. Secrets live in Secrets Manager (ADR-14) or a git-ignored
  `.env.local` for personal sandboxes.

## Git workflow

- Work on a branch named `milestone/<id>-<short-name>` (e.g. `milestone/m0-scaffold`), or `docs/<cr>-<short-name>`
  for a design change (e.g. `docs/cr-3-environments`), branched from `main`.
- Small, focused commits with clear messages. Never push to `main`; never force-push. Merge via PR.
- Every milestone ends with: all tests green, `docs/build/progress.md` updated, and a summary of what changed.

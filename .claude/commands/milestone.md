---
description: Build one milestone from docs/build/backlog.md
argument-hint: <milestone-id> [extra instructions]
---

Implement milestone $1 from docs/build/backlog.md on branch milestone/$1-<short-name from the backlog>.
Start from an up-to-date main. Use /feature-dev's approach: explore the relevant code first, plan, then implement.
Read the design docs this milestone depends on before starting.

1. Plan: list the tasks, the files you'll create or change, and the Test IDs you'll implement. Flag anything in the design
   that's unclear or seems wrong. If there's a design problem, stop and tell me instead of improvising.
2. For each task: write the tests first (Test IDs from docs/proposed/07-testing.md), then the code, then run the tests.
3. Infrastructure for this milestone: Terraform changes with terraform test, then plan for envs/dev after confirming the
   dev account with `aws sts get-caller-identity`. Wait for my approval before applying.
4. Before finishing: full test suite, lint, type check, coverage for this area. Everything must be green.
5. Run /code-review on the branch and fix confirmed issues.
6. Update docs/build/progress.md. Summarise: what was built, tests added (by ID), anything deferred, and design gaps found.
Don't merge; I'll review the branch.

## Only if this is the Stripe milestone in the backlog
Use the stripe plugin's stripe-best-practices skill and the upgrade-stripe skill. Follow docs/proposed/03-stripe.md exactly:
the per-tenant client (organization key + Stripe-Context + pinned Stripe-Version) must be the ONLY way the code can call
Stripe; add a test that fails if Stripe is called any other way. If organization keys aren't available in sandbox, use a
test-only adapter with per-account test keys behind the same client interface, and list exactly what must be verified in
staging with the real organization key. Implement every failure-matrix row as a test, using the Stripe CLI (trigger, listen)
and test clocks in sandbox mode. Include concurrency tests (parallel duplicate requests, duplicate and out-of-order events).
Before starting, confirm that only test/sandbox keys are reachable (prefixes only). Never use live keys.

## Only if this is the data migration and cutover milestone in the backlog
The old system's code and Alembic migrations are in the directory I added with /add-dir. Read only; never modify it.
If no old-repo directory has been added, stop and ask me to run /add-dir first.
Follow the migration and cutover approach in docs/proposed/00-decisions.md and the old → new mapping in
docs/proposed/05-data-model.md. Build the migration as a repeatable, idempotent script with a dry-run mode and a verification
report (row counts, sums of money per account, sampled record comparisons). Test it in dev against a copy of production data
that I provide (masked if it contains PII). Never connect to production. Write docs/build/cutover-runbook.md: step-by-step
cutover, verification checks, rollback plan, and go/no-go criteria. Don't run anything against production.

## Additional instructions
$ARGUMENTS
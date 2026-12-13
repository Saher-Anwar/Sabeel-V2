# Sabeel target system: proposed design (Phase 2)

All documents are **[PROPOSED]**. [00-decisions.md](00-decisions.md) is binding for the others; start with [09-plan.md](09-plan.md) for the combined view. Inputs are the Phase 1 docs in [../current/](../current/README.md).

| # | Document | Contents |
|---|---|---|
| 00 | [00-decisions.md](00-decisions.md) | The 14 binding ADRs (compute, framework, Docker, async, datastore, Stripe access, tenancy, auth, environments, repo, consistency, cutover, Stripe events, secrets), canonical names, risks, open questions |
| 01 | [01-architecture.md](01-architecture.md) | Context, container and network diagrams; async flows and schedules; key sequences; communication and service tables; IAM, secrets, encryption; resilience; Terraform layout |
| 02 | [02-api.md](02-api.md) | REST conventions, permission × role matrix, every endpoint, mapping of all 179 legacy methods, client changes for the portal |
| 03 | [03-stripe.md](03-stripe.md) | Stripe objects per use case, API version, org-key and `Stripe-Context` access, state machines, write and event paths, reconciliation, 22 enabled events, sequence diagrams, 39-row failure matrix |
| 04 | [04-notifications-observability.md](04-notifications-observability.md) | Notification architecture and catalogue (24 rows); logs, metrics, SLOs, the single alarm list, audit, dashboards |
| 05 | [05-data-model.md](05-data-model.md) | PostgreSQL design: domains, tenancy, indexes, concurrency, workflow state machines, retention, DynamoDB retirement, old → new data mapping |
| 05 | [05-data-model.dbml](05-data-model.dbml) | The schema (60 tables). To view it, paste the file into <https://dbdiagram.io/d> |
| 06 | [06-backend-structure.md](06-backend-structure.md) | Repository tree, layers and import rules, transactions, outbox and Stripe gateway structure, entrypoints, Docker, tooling and CI stages |
| 07 | [07-testing.md](07-testing.md) | Test levels, tools, layout and the full test catalogue (FR, API, account isolation, Stripe failure matrix, state machines, concurrency, NFR, migrations, Terraform), coverage and CI tiers |
| 08 | [08-cost.md](08-cost.md) | Monthly cost per environment at 1×, 3× and 10× load, assumptions, comparison with the as-is bill, savings options, cost risks |
| 09 | [09-plan.md](09-plan.md) | The combined plan in four pages: summary, decisions, services and main diagram, Stripe model, stack, cost, testing, traceability, build order, risks and open questions |
| 10 | [10-review-log.md](10-review-log.md) | Lead-architect consistency review of 2026-11-15: every change made across 00 – 08 and why, the hand-off register for docs not yet written, validation results |
| CR-3 | [cr-3-environments.md](cr-3-environments.md) | Change request of 2026-12-05: on-demand dev stacks in a dev account, staging and prod by CI only, owner answers P3-1 – P3-7, Phase 3 gap fixes |
| CR-4 | [cr-4-staging-prod-in-dev-account.md](cr-4-staging-prod-in-dev-account.md) | Change request of 2026-12-05 (temporary): staging and prod use the dev account until the legacy account is bootstrapped (P4-1) |
| CR-5 | [cr-5-one-vpc-per-account.md](cr-5-one-vpc-per-account.md) | Change request of 2026-12-05: one VPC per account, built by the bootstrap; CI roles build no network (P5-1, closes G-17 and G-18) |
| CR-6 | [cr-6-m2-gaps.md](cr-6-m2-gaps.md) | Change request of 2026-12-13: gaps found in M2. `migrate` creates the roles on RDS, RDS in the CI boundaries, restore by the break-glass role, `seed_local.py` from M3, the `operation` status map (P6-1 – P6-6, closes G-20 – G-24) |
| CR-7 | [cr-7-m3-gaps.md](cr-7-m3-gaps.md) | Change request of 2026-12-13: gaps found in M3. A Pre Token Generation trigger adds the verified `email` to access tokens for JIT; migration `0002` seeds the default roles and `migrate` assigns the first Admin ; the ASGI middlewares are a second `async def` exception (P7-1 – P7-3) |
| – | [img/01-container.drawio](img/01-container.drawio) | Simplified draw.io version of the 01 §2 container diagram with AWS icons (the Mermaid in 01 is authoritative) |
| – | [draft/00-sketch.md](draft/00-sketch.md), [draft/00-sketch.drawio](draft/00-sketch.drawio) | Early scratch sketch from before CR-1; superseded by 01 and not binding |

Validation (2026-11-15): every Mermaid diagram renders with `@mermaid-js/mermaid-cli`, and the DBML compiles with `@dbml/cli dbml2sql` and loads into PostgreSQL 18 (details in [10-review-log.md](10-review-log.md) §4).

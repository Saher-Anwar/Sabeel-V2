# CR-5: One VPC per account, built by the bootstrap

**Date:** 2026-12-05. **Status:** accepted by the owner (P5-1). Applied in the dev account.
**Why:** three problems with one cause, CI roles that build networks: G-17 (the permissions boundaries would outgrow
the 6,144-character limit), G-18 (a CI role cannot take over the untagged default security group and NACL of a new
VPC) and a VPC per environment and per dev stack (cost, and 5 VPCs per Region).

## 1. Owner answer

| ID | Question | Answer |
|---|---|---|
| P5-1 | One VPC per account, built by the bootstrap, with each environment's subnets inside it? | **Yes.** "I don't think more than 1 VPC is required." |

One VPC across accounts is not possible: VPC sharing needs both accounts in one Organization, and the dev account is
outside it (CR-3 P3-9). So there is one VPC while staging and prod use the dev account (CR-4), and two after the move.

## 2. Design

| Area | Before | Now |
|---|---|---|
| Owner of the network | Each root (`envs/staging`, `envs/prod`, each dev stack) | `global/bootstrap` (`module "network"`), applied by an admin: the owner in the legacy account, Claude in the dev account (CLAUDE.md) |
| VPC | One per environment and per dev stack: 10.40/20 prod, 10.41/20 staging, 10.42/20 each dev stack | `sabeel-account-vpc`, 10.40.0.0/16 in each account. Fixed /20 blocks: shared public tier 10.40.0.0/20, prod 10.40.16.0/20, staging 10.40.32.0/20, dev 10.40.48.0/20 (all dev stacks). 01 §3 offsets inside each block (private x.2.0/24, x.3.0/24; isolated x.4.0/26, x.4.64/26) |
| Isolation between environments | Separate VPCs | Own private and isolated subnets, route tables and isolated NACL per environment; the isolated NACL allows only the environment's own /20, so staging cannot reach the prod database. Security groups as in 01 §3 |
| NAT | One per environment | One per account: a NAT gateway in the legacy account (01 A-8, prod), a t4g.nano NAT instance in the dev account. One egress address per account for the Stripe key access policies (00 OQ-6) |
| Tags | `Environment = <env>` on everything | VPC, public tier, route tables, NACLs, NAT, flow logs: `Environment = shared`, which no CI role may change. Private and isolated subnets: `Environment = <env>`, so only that environment's roles may place ENIs there |
| Env roots | `module "network"` | Look up the account VPC (`Name = sabeel-account-vpc`) and their subnets by `Environment` and `Tier` |
| CI boundaries | Could create VPCs, subnets, IGW, NAT, EIPs, route tables, instances | Only security groups and rules, tagged with their environment, in the account VPC (`SgInAccountVpc`). Sizes went from 5,469 – 5,865 to 4,069 – 4,129 characters |
| Nightly apply tests | Prefix `sabeel-tftest-` (a second name prefix in the dev boundary) | `sabeel-dev-tftest-`, inside `sabeel-dev-*`; a dev stack may not be named `tftest` |

**G-17, closed.** T-TF-07 now checks each boundary against 6,144 characters minus a reserve for the services M3 – M14
add (01 §7: Lambda, SQS, RDS, Scheduler, SES, CloudWatch by name; API Gateway, Cognito, ACM by tag; Lambda ENIs,
X-Ray, and the metadata reads ci-plan already has). All three boundaries pass with about 700 characters to spare.

**G-18, closed.** The admin who applies the bootstrap owns the default security group and NACL; CI never creates a
VPC.

**Trade-offs accepted.** Staging no longer rehearses network changes before prod; a broken route reaches every
environment in the account; network changes are bootstrap applies, not CI (rare: subnets, NAT, endpoints).

## 3. Edits

01 §3 (layout, CIDRs), §8.1 (`ci-apply`, `ci-dev` rows), §10 (bootstrap, `modules/network`); 00 ADR-09 (own VPC per
environment); CR-3 §2.1 (dev network, `sabeel-tftest-`); 07 T-TF-03, T-TF-05; backlog G-17, G-18. The binding text
points here where it says otherwise.

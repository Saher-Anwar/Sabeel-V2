# 08 – Cost (target system)

Inputs: [00-decisions.md](00-decisions.md) (binding), [01-architecture.md](01-architecture.md), [04-notifications-observability.md](04-notifications-observability.md), [07-requirements.md](../current/07-requirements.md), [06-cost.md](../current/06-cost.md). All **[PROPOSED]**.
Region **us-east-1** (00 ADR-09; owner decision 2026-12-05, 08 P2-23; ca-central-1 until then). Prices: AWS Price List API through the `aws-pricing` MCP, retrieved 2026-11-14 for ca-central-1 and again 2026-12-05 for us-east-1 (Price List publication dates 2026-11-19 to 2026-12-04). **[PRICED]** = list price from the MCP. **[ESTIMATED]** = my assumption or a price not retrieved. Every sum and percentage was computed by script, not by hand (aws-billing skill rule). **Re-priced 2026-11-15 (CR-2):** 4 queues (2 FIFO at $0.50/M, 2 standard at $0.40/M, Price List ca-central-1), 7 secrets in staging, 44 custom series and 38 alarms (04 §2.4).

**Method.** On-demand list prices. No always-free tiers applied (they are shared across the AWS Organization, so they cannot be split per account); see §2 for the offset. No Savings Plans or RIs. No tax. Stripe fees excluded (Q-30); the design does not change them.

## 1. Monthly cost per environment (USD)

Load levels: **1×** = measured 30 days (259,735 requests, NFR-2); **3×** and **10×** scale portal traffic, Stripe events, emails and Cognito MAU linearly. Fixed items (NAT, RDS, secrets, KMS, metrics, alarms, schedules) do not scale.
**Dev**: CR-3 (P3-1, replacing P2-21) adds on-demand dev stacks, one per developer, in a separate dev account outside the Sabeel Organization, so the credits do not cover them. The Dev column prices one staging-shaped stack running 24×7; a stack runs only while used and is destroyed after 8 hours, so it costs about $0.044 per running hour (≈ $13/month at 3 developers × 20 h a week). It is not in the totals of the design.

| Service | Config / assumption | Prod @1× | Prod @3× | Prod @10× | Staging | Dev (optional) |
|---|---|---:|---:|---:|---:|---:|
| Lambda (api, worker, jobs, triggers) | [ESTIMATED] ARM, list price, no free tier; api 1 GB ≈150 ms avg | 0.69 | 1.89 | 6.08 | 0.10 | 0.10 |
| Lambda SnapStart (prod `api`) | [PRICED] cache 1 GB × 30 d = $3.90 per retained version; 2 versions kept (`live` + the previous one for alias rollback, 01 A-16); restores on 2 % of calls | 8.56 | 10.04 | 15.22 | 0.00 | 0.00 |
| API Gateway HTTP API | [PRICED] $1.00/M | 0.27 | 0.80 | 2.65 | 0.03 | 0.03 |
| RDS PostgreSQL instance | [PRICED] prod t4g.small Multi-AZ $0.065/h; **10×: t4g.medium Multi-AZ $0.129/h**; staging t4g.micro $0.016/h | 47.45 | 47.45 | 94.17 | 11.68 | 11.68 |
| RDS storage | [PRICED] gp3 20 GB at $0.23 (Multi-AZ) / $0.115; automated backups stay in us-east-1 inside the free allocation (§2 #9); no cross-Region copy (08 P2-23) | 4.60 | 4.60 | 4.60 | 2.30 | 2.30 |
| NAT (gateway or instance, IPv4, data) | [PRICED] gateway $0.045/h + $0.045/GB + IPv4 $0.005/h ($3.65); staging t4g.nano $0.0042/h + 8 GB EBS gp3 at $0.08 | 36.55 | 36.64 | 36.95 | 7.36 | 7.36 |
| Data transfer out | [PRICED] $0.09/GB; 1 / 3 / 10 GB | 0.09 | 0.27 | 0.90 | 0.00 | 0.00 |
| SQS | [PRICED] FIFO $0.50/M, standard $0.40/M; ≈3.2 M Lambda poll requests/mo over 5 queues dominate | 1.43 | 1.45 | 1.51 | 1.43 | 1.43 |
| Secrets Manager | [PRICED] $0.40/secret; prod 5, staging 8 (incl. 3 CI keys), Dev 5 (Turnstile secret, 08 P2-14) | 2.15 | 2.26 | 2.47 | 3.25 | 2.05 |
| KMS | [PRICED] $1/key; one CMK per env, no replica key (08 P2-23) | 1.09 | 1.27 | 1.90 | 1.05 | 1.05 |
| Cognito Essentials | [PRICED] $0.015/MAU; 250 MAU at 1× [ESTIMATED from 340 sign-ins] | 3.75 | 11.25 | 37.50 | 0.15 | 0.15 |
| SES + S3 + CloudTrail | [PRICED] $0.0001/email (1,000/mo at 1×), S3 $0.023/GB, CloudTrail data events $0.10/100k | 0.33 | 0.86 | 2.79 | 0.21 | 0.21 |
| CloudWatch logs | [PRICED] $0.50/GB ingest + $0.03/GB-mo; 1 / 2.5 / 7.5 GB | 0.53 | 1.33 | 3.98 | 0.05 | 0.05 |
| CloudWatch metrics + alarms | [PRICED] $0.30/metric, $0.10/alarm; 46 series + 40 alarms (04 §2.1, §2.4); staging and Dev: alarms in full ($4.00), series 30 % / 10 % active | 17.80 | 17.80 | 17.80 | 8.14 | 5.38 |
| X-Ray | [PRICED] $5/M traces; default sampling, 95 % / 80 % / 55 % of requests traced [ESTIMATED] | 1.42 | 3.33 | 7.42 | 0.20 | 0.20 |
| **AWS platform subtotal** | | **126.71** | **141.24** | **235.94** | **35.95** | **31.99** |
| Amplify portal (other repo, unchanged) | [ESTIMATED] as-is 3-month average $6.50 (06 §2), linear in traffic | 6.50 | 19.50 | 65.00 | – | – |
| **Total** | | **133.21** | **160.74** | **300.94** | **35.95** | **31.99** |

| Combined | 1× | 3× | 10× |
|---|---:|---:|---:|
| Prod + staging (design as proposed) | **169.16** | **196.69** | **336.89** |
| Credits, $2,000/yr ÷ 12 (Q-27; shared across the Organization, renewed yearly, 08 P2-24) | 166.67 | 166.67 | 166.67 |
| Net of credits | 2.49 | 30.02 | 170.22 |
| One dev stack, 24×7 / scheduled (§4); on demand ≈ $13/mo for 3 developers (CR-3) | +31.99 / +19.14 | | |

Re-priced 2026-12-05 for 10-review REV-15: staging and Dev alarms bill in full, and SnapStart caches 2 retained versions. The owner accepts the total above the $160 ceiling (08 P2-11). Re-priced again 2026-12-05 for 08 P2-12: the `ops-alerts` queue adds ESM polling ($0.26) and one DLQ alarm ($0.10) per environment; 08 P2-14 adds the Turnstile secret ($0.40 per environment); 08 P2-15 adds 2 `ApiLatency` series and 1 alarm ($0.70 prod, $0.28 staging, $0.16 Dev). Re-priced again 2026-12-05 for 08 P2-23: us-east-1 list prices (RDS, NAT, SnapStart, API Gateway, CloudWatch logs and S3 are cheaper there; the other unit prices are the same), no cross-Region backup copy and no replica key (−$2.50 prod), and t4g.medium at its listed $0.129/h instead of 2× the small rate. Prod + staging falls from $182.54 to $169.16. Table rows are rounded; the totals use unrounded values. 08 P2-25 (both deployments in the existing account) changes no line: every priced item is per environment, and the one CloudTrail trail is the account's first, so its management events stay free [INFERRED from CloudTrail pricing].

Other not in the table: Route 53 (not used: DNS stays with its provider, 08 P2-19), Horilla (stays in the legacy account, COS-5), CI minutes (GitHub), ACM and Budgets (free tier). Staging, X-Ray, CloudWatch free tiers: see §2.

## 2. Assumptions

| # | Area | Assumption | Basis |
|---|---|---|---|
| 1 | Requests | 263,000 portal API requests/mo at 1× (NFR-2: 259,735 per 30 d). Plus 8,640 health checks (5 min) and 1,500 Stripe events at 1× | [M] 07 NFR-2; [ESTIMATED] rest |
| 2 | Peak | Peak minute 38 RPS at 1× (≈ 380 at 10×) needs about 21 `api` environments; reserved concurrency is 40 (A-9) | 07 NFR-4/5 |
| 3 | Lambda | `api` 1 GB, 150 ms average billed (p50 is 56 ms, NFR-5; the mean includes cold starts and Stripe calls). `worker` 0.5 GB × 1.5 s per batch of 5. `jobs` 20,280 invocations/mo × 0.4 s (two 5-min jobs, one 15-min job, 4 daily jobs). 2 % of `api` calls restore from SnapStart | [ESTIMATED] |
| 4 | Queues | 7,000 messages/mo at 1× across 5 queues (plus a few hundred alarm messages). ESM polling: 5 pollers × 5 queues × long-poll 20 s ≈ 3.24 M requests/mo, 40 % of them FIFO | [ESTIMATED] |
| 5 | Payload sizes | API response ≈ 3 KB (1 GB/mo out at 1×); Stripe call ≈ 8 KB; SES receipt PDFs ≈ 100 KB | [ESTIMATED] |
| 6 | NAT data | 1 / 3 / 10 GB/mo through NAT (Stripe, Secrets Manager, SES, health checks). S3 uses the free gateway endpoint | [ESTIMATED] |
| 7 | Log volume | 1.0 GB/mo prod at 1× (≈ 2 KB per request incl. START/END/REPORT, access logs, REJECT flow logs, `jobs`); 2.5 and 7.5 GB at 3× and 10×. Retention 30 d prod / 14 d staging (A-17). The as-is 7.4 GB came from `log_event` dumps (06 COS-7) and is not repeated | 04 §2.1; [ESTIMATED] |
| 8 | Metrics | 46 custom series and 40 alarm metrics, as in 04 §2.1 and §2.4 (one school). They scale with dimensions, not with traffic | 04 |
| 9 | Storage growth | RDS stays at 20 GB: data is thousands of rows (NFR-14). S3 `private`: 5 GB at 1× growing with traffic, versioning ×1.3. Backups stay inside the free allocation (100 % of provisioned storage) | [ESTIMATED] |
| 10 | Email | 1,000 sends/mo at 1× (as-is 466 incl. test, NFR-11, plus Cognito mail now through SES). 3,000 at 3× | [ESTIMATED] |
| 11 | Schools | One school, none planned [OWNER-CONFIRMED, 08 P2-7]. Not a cost driver: no per-school secret, resource, key or metric dimension | 08 P2-7 |
| 12 | Cognito | 250 MAU at 1× (341 users, 340 sign-ins per 30 d, NFR-1); billed Essentials MAU were 150 / 132 / 118 in Sep / Oct / Nov 2026 [CONFIRMED, Cost Explorer], so 250 is headroom | [ESTIMATED] |
| 13 | Staging | 24×7, ≈ 30,000 API requests/mo (CI, smoke tests, health check), 10 MAU | [ESTIMATED] |
| 14 | Always-free tiers | Not applied. [ESTIMATED] offset if applied: Cognito 10k MAU ($3.75), CloudWatch 10 metrics + 10 alarms + 5 GB logs (≈ $4.6), SQS 1 M and Lambda requests/GB-s (≈ $1.5), X-Ray 100k traces (≈ $0.5): **≈ $10/mo**, shared by the Organization | AWS free-tier terms, not in the Price List API |
| 15 | Prices not retrieved | EventBridge Scheduler ($1/M after 14 M free: 20k/mo = $0), SNS, Database Insights Standard ($0, 01 Requests to cost). No inter-Region item remains (08 P2-23) | [ESTIMATED] |

## 3. Comparison with the as-is (06-cost.md)

As-is baseline: Sep–Oct average gross **$161.59/mo** (06 COS-1), covering Prod + Test and Amplify. The per-service rows below use the same Sep–Oct averages and sum to $160.76; the remaining $0.83 is Horilla's partial EC2/EBS/IPv4 usage, which is left out [INFERRED, 06 §6]. Proposed at 1×, prod + staging: **$169.16** (+$7.57, +4.7 % against $161.59; us-east-1, 08 P2-23).

| Area | As-is (06) | Proposed 1× (prod + staging) | Change | Why |
|---|---|---|---|---|
| VPC interface endpoints | 117.28 | 0 | **−117.28** | No interface endpoints (ADR-01, A-8, COS-2) |
| NAT | 0 (none existed) | 43.90 | **+43.90** | All Lambdas are in the VPC and need egress (A-8, ARC-16/21). Gateway $32.85 + IPv4 $3.65 prod; instance $3.07 + EBS + IPv4 staging |
| RDS | 29.23 | 66.03 | **+36.80** | Prod moves from single-AZ t4g.micro to Multi-AZ t4g.small (ADR-05, NFR-13, NFR-26); 14-day PITR; no cross-Region copy (08 P2-23); test stays small |
| CloudWatch (metrics, alarms, logs) | 2.00 | 26.52 | **+24.52** | First monitoring (NFR-19, MON-1): $17.80 prod metrics and alarms, $8.14 staging (alarms in full). Log ingest falls (no `log_event`) |
| Lambda + SnapStart | 0.00 (free tier) | 9.35 | +9.35 | SnapStart cache $3.90 × 2 retained versions (REQ-2, p99); no free tier applied |
| Cognito, SQS, X-Ray | 0.00 | 8.38 | +8.38 | Essentials MAU, ESM polling of 5 queues, tracing (MON-7); the as-is stayed inside free tiers |
| KMS + Secrets Manager | 1.42 | 7.54 | +6.12 | CMK per env (A-10; no replica, 08 P2-23), 5 secrets in prod and 8 in staging (ADR-14, incl. Turnstile) vs 1 key and 1 secret |
| API Gateway | 2.17 | 0.30 | −1.87 | HTTP API at $1.00/M instead of REST at $3.50/M; the test environment's requests are included in both |
| S3, SES, DynamoDB, data transfer | 0.69 | 0.63 | −0.06 | DynamoDB removed (ADR-05); S3 adds versioning and the CloudTrail bucket |
| Amplify | 7.97 | 6.50 | −1.47 | Same service (COS-8); modelled at the 3-month average $6.50, Oct was $6.69 |

Net: the endpoint bill (−$117) is replaced by NAT, Multi-AZ RDS and monitoring (+$105) and smaller items (+$20). Fixed cost is about 92 % of the total at 1× (variable part = (3× − 1×) ÷ 2); traffic barely moves it. The rounded rows sum to $169.15.
**Conflicts reported here** (all resolved on 2026-11-15 by editing 00: R-2, ADR-01, ADR-14, and 01 AR-7):

| # | Conflict | Detail |
|---|---|---|
| C-1 | 00 R-2 said ≈ **$141/mo** incl. Amplify; this doc got **$168.91**, now **$173.09** after CR-2 | Largest gaps: staging metrics and alarms ($4.50), IPv4 on both NATs ($7.30; 00 ADR-01 quotes $36.50 NAT without the EIP), Cognito ($3.90), X-Ray + SQS polling ($3.20), RDS ≈ $1.50 x-Region backup, no free tiers. With the ≈$10 free-tier offset (§2 #14) the total is ≈ **$163**, just above the $160 ceiling (NFR-26). Resolved: 00 R-2 now quotes this doc |
| C-2 | 01 AR-7 used NAT data processing $0.045/GB | The Price List says **$0.05/GB** in ca-central-1 [PRICED]; immaterial ($0.05–0.50/mo). Resolved: 01 AR-7 updated (us-east-1 since 08 P2-23: $0.045/GB [PRICED]) |
| C-3 | 00 ADR-14 said $1.20/mo for 3 secrets | Prod holds 4 (RDS master secret, 01 §8.2), staging 7 (3 CI keys): $4.40 combined. Resolved: ADR-14 updated |

## 4. Savings options and trade-offs

| Option | Saves (monthly) | Trade-off |
|---|---|---|
| **RDS Reserved Instance**, prod t4g.small Multi-AZ, 1 yr, no upfront [PRICED $0.0465/h vs $0.065] | $13.51 (−28 %) | 1-year commitment on an instance that the 10× case would replace by t4g.medium (a size-flexible RI covers it only within the t4g family). Partial upfront ($195 + $0.0223/h) saves $14.92/mo |
| **Savings Plans** | ≈ $0 | Compute Savings Plans cover Lambda, Fargate, EC2 only. Prod Lambda is $5–12/mo, NAT and RDS are not covered. Not worth a commitment. (Database Savings Plans: not in the Price List MCP, [UNKNOWN]) |
| **Graviton** | Already applied | Lambda arm64 (ADR-01) and t4g RDS/NAT instance. No further saving |
| **Schedule Dev down** (weekdays 10 h; RDS stop/start, NAT instance stop) | $12.85 (Dev $31.99 → $19.14) | RDS auto-restarts after 7 days stopped; needs a scheduler; storage, secrets, KMS, metrics stay. Staging should stay 24×7 for CI and the 15-min Stripe destination check |
| **Dev on demand only** | ≈ $19 (vs $31.99 always on) | ADR-03 gives local Docker + sandboxes for daily work. P2-21 (no Dev) was replaced by CR-3 P3-1: dev stacks exist only while used and are destroyed after 8 h, ≈ $13/mo for 3 developers |
| **Log retention** 30 d → 14 d prod | ≈ $0.02 | Negligible at this volume; retention is a PII decision (A-17), not a cost one |
| **X-Ray sampling** fixed 5 % (instead of default 1/s + 5 %) | $0.00 / $3.00 / $6.63 at 1× / 3× / 10× | Fewer traces for rare errors. Cheap insurance at 10× |
| **Custom metrics**: drop low-value series (Stripe latency, `JobCompleted`, 04 R-O1) | $0.30 each; 10 series = $3.00 | Less dashboard detail; same data stays in Logs Insights |
| **NAT: Gateway → NAT instance in prod** | $29.14 (gateway $32.85 → t4g.nano $3.07 + EBS $0.64) | Single instance, manual patching, no managed failover; throughput limits. 00 R-2 already lists it as the fallback; staging uses it |
| **NAT: Gateway → Single-AZ only is already the design** | – | A second gateway would add $36.50 (rejected, 01 AR-1; the owner accepts single-AZ egress, 08 P2-13) |
| **NAT: Regional NAT Gateway** | [UNKNOWN] | The MCP listed a Regional NAT Gateway SKU at the zonal hourly rate (ca-central-1, 2026-11-14; not re-checked for us-east-1); its billing unit per AZ was not verified |
| **NAT: VPC endpoints** | negative | Each interface endpoint is ≈ $14.60/mo per 2 AZs (06 §4); Secrets Manager + SQS + SES = +$44, more than NAT's $36.55 at this traffic (COS-2) |
| **RDS single-AZ in prod** | $26.39 (instance $24.09 + storage $2.30) | Manual restore after an AZ loss; rejected in ADR-05 |

## 5. Biggest cost risks

| ID | Risk | Size | Trigger / control |
|---|---|---|---|
| CR-1 | **Fixed cost vs the ceiling.** 1× is $169.16 (us-east-1, 08 P2-23), or ≈ $159 with free tiers, against the $160 ceiling (NFR-26) and $166.67/mo of credits (net $2.49/mo). At 3× net is $30/mo; at 10× net is $170/mo. The owner accepts the overrun (08 P2-11) | High | The credits renew yearly and are shared across the Organization (08 P2-24), so the legacy account draws on them too until it is switched off (CR-9). Set the AWS Budgets at 80 %/100 % of the actual credit, not $160 (01 §7) |
| CR-2 | **Credits end.** The credits renew yearly (08 P2-24), so this needs the programme to stop. The proposed system has no cheap fallback: ≈ 84 % of prod's AWS cost is RDS Multi-AZ + NAT + CloudWatch metrics and alarms | Medium | Dev not created; RDS RI (−$14); NAT instance (−$29); drop series (−$3) → ≈ $124 at 1× |
| CR-3 | **p99 fallback.** If SnapStart misses p99 < 1 s (00 R-1): provisioned concurrency of 2 × 1 GB = **+$21.60/mo** [PRICED upper bound, x86 rate, us-east-1]; Fargate ≈ +$31/mo (00 ADR-01, [ESTIMATED]) | Medium | Load test before go-live |
| CR-4 | **10× needs a bigger database.** t4g.medium Multi-AZ ($0.129/h) doubles RDS to $94.17 (+$46.72). CPU credits on burstable instances: sustained load triggers throttling or unlimited-mode charges | Medium | Alarm on `CPUCreditBalance`; load-test at 3× before choosing |
| CR-5 | **Log or trace explosion.** 1 GB → 7.5 GB at 10× is only $3.45, but a debug flag or a `log_event` regression (as-is 7.4 GB at 1×) adds ≈ $3.50/mo per 7 GB. A retry storm like the 41,199-request day (Q-18) adds ≈ nothing in API Gateway but could add Lambda + X-Ray cost | Low | Powertools log level in Terraform; fixed X-Ray sampling at 10× |
| CR-6 | **Cognito MAU at no free tier** reaches $37.50 at 10×. Real exposure is $0 while under 10,000 MAU: the free tier applies [CONFIRMED 2026-12-05, Cost Explorer: Sep–Nov MAU billed at $0] | Low | Done (OQ 6) |
| CR-7 | **Metric dimensions.** Each added dimension value adds series at $0.30. With one school (08 P2-7) there is no `School` dimension | Low | Keep high-cardinality cuts in Logs Insights, not metrics |
| CR-8 | **NAT data.** $0.045/GB: today's ≈ 1 GB/mo is under $0.05. A bulk job that streams files from S3 through NAT (not the gateway endpoint) or large Stripe backfills would show up here | Low | The S3 gateway endpoint is in A-8; alarm on NAT bytes |
| CR-9 | **Migration overlap.** The legacy stack (≈ $160/mo) runs alongside the new prod only until it is switched off after cutover (no rollback, 08 P2-8). Both draw on the same shared credits (08 P2-24): legacy + staging ≈ $196/mo during the build, legacy + new prod + staging ≈ $329/mo until the switch-off, against $166.67/mo of credits. The legacy Cognito pool stays until the bulk import, and the backups add a little storage | Low | Delete the legacy VPC endpoints first after cutover; endpoints are $117 of the legacy bill |

Stripe fees are unchanged by this design and are excluded (Q-30).

## Risks (this doc)
- **R-C1** Free-tier offset, EventBridge Scheduler and SNS are not from the Price List [ESTIMATED]; each is under $1/mo except the free-tier offset.
- **R-C2** The load model is linear. Real 3× and 10× traffic may cluster in short peaks (23:00–04:00 UTC and Sat–Tue, NFR-3), which changes cold-start counts, SnapStart restores and RDS CPU more than the monthly totals.
- **R-C3** (Closed 2026-12-05, 08 P2-23: no second region, so no cross-Region backup or transfer is priced.) ca-west-1 backup price and inter-Region transfer were not retrieved; $1.50/mo is a placeholder.

## Open Questions
| # | Question | Why it matters |
|---|---|---|
| 1 | (Resolved 2026-12-05, 08 P2-24: they renew yearly, the balance lasts until the next renewal, and they are shared across the Organization, so they cover the new accounts.) When do the $2,000/yr credits renew, and what is the balance (06 Q1)? | Decides whether even 1× is covered (CR-1, CR-2) |
| 2 | (Resolved 2026-12-05, 08 P2-11: the overrun is accepted, ≈ $173 as quoted and ≈ $180 after the REV-15 re-pricing and ≈ $169 in us-east-1 (08 P2-23); no savings taken now.) Does the owner accept the cost against the $160 ceiling? | C-1, 00 R-2 |
| 3 | (Resolved 2026-12-05, 08 P2-21: no Dev environment; prod + staging only. Changed 2026-12-05 by CR-3 P3-1: on-demand per-developer stacks in a separate dev account.) Is a Dev AWS environment wanted? ADR-09 says no | $34.15 or $20.07 |
| 4 | (Resolved 2026-12-05, 08 P2-23: the new `sabeel-prod` account, in us-east-1; the as-is us-east-1 rate applies. Superseded 2026-12-05 by 08 P2-25: the existing app stays in the legacy account.) Which account hosts Amplify and in which Region (01 OQ-A4)? | Amplify price here is the us-east-1 as-is rate |
| 5 | (Resolved 2026-12-05, 08 P2-7: one school, none planned.) How many schools in the next 2 years (00 OQ-9)? | CR-7 |
| 6 | (Resolved 2026-12-05 by evidence, not an owner question: Cost Explorer shows Cognito Essentials MAU billed at $0 in Sep, Oct and Nov 2026 (150, 132, 118 MAU) in the account that will hold both deployments (08 P2-25) [CONFIRMED, `ce GetCostAndUsage`]; the free tier applies.) Is the Cognito Essentials free tier (10k MAU) active on this Organization? | CR-6 |

## Requests to other docs

Status after the 2026-11-15 review ([10-review-log.md](10-review-log.md)).

| Doc | Request | Status |
|---|---|---|
| 00-decisions | R-2: replace "≈ $141/mo" with this doc's $168.91 (≈ $159 with free tiers) and state the ceiling decision (OQ 2). ADR-01: NAT gateway cost is $40.15/mo with the EIP; ADR-14: secrets cost $1.60 prod, $2.00 staging | Done in 00 CR-2 with the re-priced figures ($173.09, ≈ $163; staging secrets $2.80). The ceiling decision stays with the owner (OQ 2) |
| 01-architecture | AR-7: use $0.05/GB. §7 Budgets: base the 80 %/100 % thresholds on credits per account (CR-1) | Done in 01 AR-7 and §7 |
| 04-notifications-observability | Decide the number of custom series and whether staging emits all 40 (≈ $3 of staging cost); set a fixed X-Ray sampling rule | Done: 46 series and 40 alarms (04 §2.1; `dlq-ops-alerts` added by 08 P2-12, `ApiLatency` and `api-p99-stripe-high` by P2-15); staging emits the same series, priced at 30 % active; default X-Ray rule until 100k traces a month, then fixed (04 O-3) |
| Ops | Alarm on RDS `CPUCreditBalance` and NAT bytes; budget alert per account | Done in 04 §2.4 (`rds-pressure`, `nat-anomaly`, AWS Budgets row) |
| Migration | Delete legacy VPC endpoints right after cutover (CR-9) | Open: no Migration doc yet; carried in the 09-plan build order |

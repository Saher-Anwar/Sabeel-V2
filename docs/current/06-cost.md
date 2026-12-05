# 06 — AWS Cost (As-Is)

Scope: AWS account `0062****3945`, region `us-east-1` (us-east-2 shows $0.00). Last 3 full months: **Aug, Sep, Oct 2026** (today = 2026-11-11; CE `Estimated=false` for all three).
Metric: `UnblendedCost`, `RECORD_TYPE=Usage` (gross) unless stated. Read-only: only `ce:GetCostAndUsage`, `ce:GetTags`, and describe/list/get calls were used.

## 1. Access and method

| Item | Result | Label |
|---|---|---|
| Cost Explorer (`GetCostAndUsage`) | Allowed, data returned for all 3 months | [CONFIRMED] |
| Resource-level CE (`GetCostAndUsageWithResources`) | AccessDenied: "Resource-level data granularity is an opt-in only feature … PAYER account's Cost Explorer Settings". Not worked around | [CONFIRMED] |
| Cost allocation tags (`ce get-tags`) | Empty list: no activated cost-allocation tags, so no tag-based split in CE | [CONFIRMED] |
| Linked accounts | Single account only (`LINKED_ACCOUNT` returned one value) | [CONFIRMED] |
| AWS Pricing MCP | Not needed: CE was allowed. Unit rates were derived from the bill (see §5) | [CONFIRMED] |
| Credits | Credits are applied to the bill: a query without the Usage filter nets to $0.00 per service (see §2) | [CONFIRMED] |
| Credit amount | $2,000 per year | [OWNER-CONFIRMED, [08](08-answers.md) Q-27] |
| Payer account | Owned by the same organisation and able to enable cost-allocation tags and resource-level CE data (not enabled today, see COS-4) | [OWNER-CONFIRMED, 08 Q-28] |

Equivalent CLI used (executed through boto3 `ce` client):

```
aws ce get-cost-and-usage --time-period Start=2026-08-01,End=2026-11-01 --granularity MONTHLY \
  --metrics UnblendedCost --group-by Type=DIMENSION,Key=SERVICE \
  --filter '{"Dimensions":{"Key":"RECORD_TYPE","Values":["Usage"]}}'
# per top-5 service: add --metrics UnblendedCost UsageQuantity --group-by Type=DIMENSION,Key=USAGE_TYPE
#                    and a SERVICE filter ANDed with the Usage filter
```

## 2. Cost by service (gross usage, before credits), USD

| Service | Aug 2026 | Sep 2026 | Oct 2026 | Avg | Main driver |
|---|---:|---:|---:|---:|---|
| Amazon Virtual Private Cloud | 58.46 | 115.20 | 119.36 | 97.67 | Interface VPC endpoint hours (`USE1-VpcEndpoint-Hours`: 5,846 / 11,520 / 11,902 h) |
| Amazon RDS | 19.33 | 28.26 | 30.21 | 25.93 | `db.t4g.micro` instance hours (1,004 / 1,440 / 1,556 h), then gp3 storage |
| AWS Amplify | 3.57 | 9.25 | 6.69 | 6.50 | Hosting compute duration (`HostingComputeRequestDuration`, 35.5k / 115.0k / 103.8k GB-s) |
| Amazon API Gateway | 0.79 | 2.44 | 1.91 | 1.71 | REST API requests (225k / 697k / 546k) |
| Amazon CloudWatch | 0.00 | 2.68 | 1.33 | 1.34 | Vended-log ingestion (`VendedLog-Bytes`: 3.7 / 10.1 / 7.4 GB) |
| AWS KMS | 1.00 | 1.00 | 1.00 | 1.00 | 1 key (flat monthly) |
| EC2 – Compute | 0.00 | 0.00 | 1.42 | 0.47 | `BoxUsage:t3.small`, 68.2 h (instance launched 2026-10-29) |
| Amazon S3 | 0.36 | 0.49 | 0.54 | 0.46 | Storage (not itemised) |
| AWS Secrets Manager | 0.40 | 0.40 | 0.44 | 0.41 | 1 secret → 2 secrets from 2026-10-29 |
| Amazon DynamoDB | 0.09 | 0.17 | 0.03 | 0.10 | Not itemised |
| EC2 – Other | 0.00 | 0.00 | 0.22 | 0.07 | EBS gp3 volume (2.78 GB-month) |
| Amazon SES | 0.02 | 0.08 | 0.05 | 0.05 | Not itemised |
| Lambda, Cognito, SNS, SQS, CloudFormation, Glue | 0.00 | 0.00 | 0.00 | 0.00 | Within free tier / no charge [INFERRED: $0.00 line items]. Glue has no databases or jobs in us-east-1 (`glue get-databases`/`get-jobs` → 0, review 2026-11-12) |
| EventBridge, X-Ray | – | – | – | – | No CE line item in any of the 3 months (EventBridge: 3 prod + 3 test cron rules; X-Ray: tracing off). [CONFIRMED absent from CE; re-checked in review] |
| Tax | 0.00 | 0.00 | 0.00 | 0.00 | — |
| **Total gross usage** | **84.00** | **159.97** | **163.21** | **135.73** | VPC endpoints = 69.6% / 72.0% / 72.9% of total |
| Credits applied | −84.00 | −159.97 | −163.21 | −135.73 | Credit offsets 100% of every service line |
| **Net invoice (unblended)** | **0.00** | **0.00** | **0.00** | **0.00** | [CONFIRMED] |

3-month gross total: **$407.18**. The credits are $2,000 a year [OWNER-CONFIRMED, 08 Q-27]; their renewal date and current balance are not visible through the calls permitted (see Open Questions).

## 3. Top 5 services by usage type [CONFIRMED]

| Service | Usage type | Aug | Sep | Oct | Quantity (Aug / Sep / Oct) |
|---|---|---:|---:|---:|---|
| VPC | `USE1-VpcEndpoint-Hours` | 58.46 | 115.20 | 119.02 | 5,846 / 11,520 / 11,902 h |
| VPC | `USE1-PublicIPv4:InUseAddress` | 0 | 0 | 0.34 | 68.2 h (Oct only) |
| RDS | `InstanceUsage:db.t4g.micro` | 16.06 | 23.04 | 24.90 | 1,003.7 / 1,440 / 1,556.2 h |
| RDS | `RDS:GP3-Storage` | 3.10 | 4.60 | 4.81 | 27.0 / 40.0 / 41.8 GB-month |
| RDS | `RDS:ChargedBackupUsage` | 0.16 | 0.62 | 0.50 | 1.7 / 6.5 / 5.3 GB-month |
| Amplify | `HostingComputeRequestDuration` | 1.97 | 6.39 | 5.77 | 35.5k / 115.0k / 103.8k GB-s |
| Amplify | `BuildDuration` | 0.94 | 1.39 | 0.31 | 93.7 / 138.5 / 31.4 min |
| Amplify | `DataTransferOut` | 0.59 | 1.27 | 0.44 | 3.9 / 8.5 / 2.9 GB |
| Amplify | `HostingComputeRequestCount` | 0.07 | 0.20 | 0.17 | 218k / 683k / 576k |
| API Gateway | `ApiGatewayRequest` | 0.79 | 2.44 | 1.91 | 224,786 / 697,485 / 545,542 |
| CloudWatch | `VendedLog-Bytes` | 0.00 | 2.61 | 1.25 | 3.7 / 10.1 / 7.4 GB |
| CloudWatch | `DataProcessing-Bytes` | 0.00 | 0.08 | 0.07 | 0.08 / 0.26 / 0.22 GB |
| CloudWatch | `TimedStorage-ByteHrs` | 0.00 | 0.00 | 0.01 | 0.4 / 2.6 / 5.2 GB-month |

Absent from all three months: NAT gateway hours/data, Lambda GB-seconds, inter-AZ/internet data-transfer lines of any size (`AWS Data Transfer` ≈ −$0.0001).
[CONFIRMED] No NAT gateway exists (`ec2 describe-nat-gateways` → empty).

## 4. Drivers: VPC interface endpoints [CONFIRMED]

`ec2 describe-vpc-endpoints` returns 12 endpoints in 2 CloudFormation-created VPCs. Only Interface endpoints incur hourly charges; Gateway endpoints (S3, DynamoDB) are free.

| Stack | VPC | Interface endpoints (each in 2 subnets/AZs) | Gateway endpoints | Endpoint-AZ units |
|---|---|---|---|---:|
| Membership-Module-Prod-Env | `vpc-06198de9…` | Lambda, SQS, KMS, SES (`email`) | S3, DynamoDB | 8 |
| Membership-Module-Test-Env | `vpc-0209be8d…` | Lambda, SQS, KMS, SES (`email`) | S3, DynamoDB | 8 |

- Sep: 11,520 h ÷ 720 h = **16.0** endpoint-AZ units; Oct: 11,902 h ÷ 744 h = **16.0**. [CONFIRMED]
- Aug: 5,846 h ÷ 744 h ≈ 7.9 units, i.e. roughly half-price; the endpoints were created in August. [INFERRED from hours] Creation dates: one group 2026-08-06 → 08-19 01:52 UTC and a second set at 2026-08-19 05:02 UTC, minutes before the prod RDS instance; which group belongs to which stack was not checked [CONFIRMED dates, `ec2 describe-vpc-endpoints`, 08 R-16].
- Rate observed on the bill: $0.01 per endpoint-AZ-hour → about $14.60 per endpoint per month (2 AZs) → about $58.40 per environment per month.
- Split by environment: Test and Prod have identical endpoint sets, so each carries about half: $57.60 (Sep) and $59.51 (Oct). [INFERRED from identical counts; CE cannot split it, see §6 and COS-4]

## 5. Cost drivers & waste

Facts only; no recommendations (Phase 1).

| Area | Observation | Evidence | Label |
|---|---|---|---|
| VPC interface endpoints | 16 endpoint-AZ units = ~73% of gross spend; hourly, independent of traffic. Test duplicates Prod's endpoint set | §4; CE usage type | [CONFIRMED] |
| NAT gateway | None deployed; no NAT charges | `describe-nat-gateways` empty | [CONFIRMED] |
| RDS: Sabeel DBs | 2 × `db.t4g.micro`, postgres 16.4, single-AZ, 20 GB gp3, 7-day backups. Per DB in Oct: ≈ $11.90 instance (744 h × $0.016) + $2.30 storage | `rds describe-db-instances`; billed rate $24.8987 ÷ 1,556.17 h = $0.016/h | [CONFIRMED] |
| RDS: idle-ness (14 d, 2026-10-28 → 11-11) | Prod: CPU avg 3.85%, connections avg 2.8 (max 18). Test: CPU avg 3.69%, connections avg 0.12 (max 11). Both run 24×7 | CloudWatch `AWS/RDS` `CPUUtilization`, `DatabaseConnections` daily stats | [CONFIRMED] |
| Test environment always on | Test API Gateway: 122k / 194k / 81k requests (Aug / Sep / Oct) vs Prod 112k / 519k / 487k. Test fixed costs (endpoints, RDS) accrue regardless | CloudWatch `AWS/ApiGateway` `Count` for `test-users-api`, `prod-users-api` | [CONFIRMED] |
| Lambda memory | 65 functions: 128 MB (most), 256 MB, 512 MB (TaxReceipt ×2, nodejs20.x). Lambda bills $0.00 in all 3 months, so memory sizing has no cost impact today | `lambda list-functions`; CE | [CONFIRMED] / free-tier cause [INFERRED] |
| Log retention | All 125 log groups have **no retention policy** (never expire). 6.56 GB stored (Prod 3.86, Test 2.24, Amplify 0.47). Storage cost is $0.01 in Oct, so impact is currently negligible | `logs describe-log-groups` (`retentionInDays` null on all) | [CONFIRMED] |
| Orphan log groups | 123 Lambda log groups vs 65 Lambda functions → 63 groups (5.3 MB) have no matching function. Name prefixes: `Membership-…` 42, `sabeel-…` 19, `dev-…` 1, `non-prod-…` 1. Only the Test and Prod stacks are deployed | Same call + `cloudformation list-stacks` | [CONFIRMED] counts; leftover-from-deleted-stacks [INFERRED] |
| Largest log groups | Prod IdentityService 1.1 GB, Prod StudentApplicationService 0.93 GB, Prod FinancialService 0.89 GB, Prod ClassroomEnrollmentService 0.78 GB, Test IdentityService 0.67 GB | `describe-log-groups` `storedBytes` | [CONFIRMED] |
| CloudWatch ingestion | Vended-log ingestion $2.61 (Sep) / $1.25 (Oct), produced by the Lambda services. VPC Flow Logs, WAF logging, log delivery sources and API access logs were ruled out (08 Q-29 evidence) | CE usage type `VendedLog-Bytes` | [CONFIRMED] cost; source [OWNER-CONFIRMED, 08 Q-29] |
| Amplify | One app `Sabeel-Platform` (`WEB_COMPUTE`, created 2026-05-09). SSR compute is the main charge; Sep peak $9.25 | `amplify list-apps`; CE | [CONFIRMED] |
| API Gateway | 2 REST APIs, EDGE type (`prod-users-api`, `test-users-api`); no HTTP/WebSocket APIs. CloudWatch `Count` (Oct: 487,148 Prod + 81,072 Test) is consistent with the billed 545,542 requests | `apigateway get-rest-apis`, `apigatewayv2 get-apis` | [CONFIRMED] |
| KMS / Secrets | 1 KMS key ($1.00) shared by all stacks via `PaymentKeysKmsKeyArn`; 1 Sabeel secret (`StripeCredentials`, $0.40) | `samconfig.toml:10,21,31,42`; `secretsmanager list-secrets` | [CONFIRMED] |
| Data transfer | Negligible: Amplify DataTransferOut ≤ 8.5 GB/month, no other transfer line | CE | [CONFIRMED] |
| Stripe fees | Not AWS cost and not part of the total cost of ownership for this comparison | — | [OWNER-CONFIRMED, 08 Q-30] |

## 6. Other workloads in the account

| Workload | Resources | Created | Evidence | Label |
|---|---|---|---|---|
| **Horilla HR** (tag `Project=horilla-hr`), unrelated to the membership module; out of Sabeel's scope, a separate project sharing the account [OWNER-CONFIRMED, 08 Q-20] | EC2 `i-0d41f2cb…` `t3.small` (running), RDS `horilla-hr-db` (`db.t4g.micro`, postgres 16.15, 20 GB gp3, in default VPC `vpc-02230083…`), Secret `horilla-hr/prod`, public IPv4 | 2026-10-29 (EC2 03:47 UTC, RDS 03:50 UTC) | `ec2 describe-instances`, `rds describe-db-instances`, `secretsmanager list-secrets` | [CONFIRMED] |
| Sabeel Test + Prod stacks | `Membership-Module-Test-Env` (created 2026-06-12), `Membership-Module-Prod-Env` (created 2026-02-26), plus SAM artefact stack `aws-sam-cli-managed-default` (2025-09-23). These are the only stacks in any enabled region; the `dev` and `saher` samconfig environments are not deployed | — | `cloudformation list-stacks` per region (08 R-17) | [CONFIRMED] |

Horilla's share of cost (derived from the Oct bill, which only includes 68.2 h of it):

| Line | Oct cost (USD) | Basis |
|---|---:|---|
| EC2 `t3.small` | 1.42 | CE `BoxUsage:t3.small` (68.2 h × $0.0208) |
| EBS gp3 | 0.22 | CE `EBS:VolumeUsage.gp3` (2.78 GB-month) |
| Public IPv4 | 0.34 | CE `PublicIPv4:InUseAddress` (68.2 h × $0.005) |
| RDS instance | 1.09 | 68.17 h × $0.016 (billed Oct hours 1,556.17 = 2 × 744 + 68.17) |
| RDS storage | 0.21 | 20 GB × (68.17 ÷ 744) × $0.115 |
| Secrets Manager | 0.04 | Oct secret quantity 1.09 |
| **Horilla total (Oct)** | **3.32 (2.0% of gross)** | [INFERRED]: resources are tagged and creation timestamps match billed hours exactly; CE itself cannot separate them |

[INFERRED] Full-month run-rate for Horilla at the observed unit rates: about **$35.60/month** (EC2 15.18, RDS instance 11.68, RDS storage 2.30, EBS 2.38 assuming ~30 GB, IPv4 3.65, secret 0.40). It will first appear in a full-month bill for November 2026. The EBS size is inferred from 2.78 GB-month over 68.2 h; the volume was not described.

**Unattributable with the access available:**

| Cost | Why |
|---|---|
| Test vs Prod split of VPC endpoints, API Gateway, CloudWatch, S3, DynamoDB, SES, Amplify | No active cost-allocation tags; resource-level CE not enabled; Amplify has one app and its serving environment is unknown. Only the VPC endpoint (equal counts) and API Gateway (CloudWatch request counts) splits can be estimated |
| RDS backup storage ($0.50 in Oct) | Billed per account, not per instance |
| KMS $1.00, Secrets `StripeCredentials` $0.40 | Shared by both environments |

## 7. RDS instance history (explains Aug vs Sep/Oct RDS hours)

| Instance | Created | Note |
|---|---|---|
| `…test-env-dbinstance-yhxubhuz3ivm` | 2026-08-03 12:58 UTC | Stack created 2026-06-12, so this DB instance is not the original one [INFERRED] |
| `…prod-env-dbinstance-okas43b0gvto` | 2026-08-19 05:06 UTC | Stack created 2026-02-26, so also not the original [INFERRED] |
| `horilla-hr-db` | 2026-10-29 03:50 UTC | Separate workload (§6) |

Aug hours: Test 683.0 h + Prod 306.9 h = 989.9 h from the creation dates vs 1,003.7 h billed → ~13.7 h unexplained, likely predecessor instances running before replacement [INFERRED]. A manual snapshot of an earlier Test DB instance was taken 2026-08-03 13:38 UTC, named like a CloudFormation delete-with-snapshot, so the Test DB was replaced when the nested school stack was removed [INFERRED, `rds describe-db-snapshots`, 08 R-16]. No manual prod snapshot exists [CONFIRMED]. The Aug→Sep jump in RDS cost is explained by both DBs running a full month.

## Issues

| ID | Severity | Issue | Evidence | Impact |
|---|---|---|---|---|
| COS-1 | High | 100% of gross AWS usage is offset by credits; net invoice is $0.00 for Aug–Oct. Credits are $2,000 a year [OWNER-CONFIRMED, 08 Q-27]; renewal date and balance are unknown | CE grouped by `RECORD_TYPE`: Credit = −Usage in each month | Sep/Oct gross averages $161.59/month ≈ $1,939/year for Sabeel alone; with Horilla (~$35.60/month) the account runs ≈ $2,366/year, about $366 above the yearly credit [INFERRED from §2 and §6] |
| COS-2 | High | VPC interface endpoints are ~73% of gross spend: 16 endpoint-AZ units billed hourly (Lambda, SQS, KMS, SES × 2 AZs × 2 environments) | `ec2 describe-vpc-endpoints`; CE `USE1-VpcEndpoint-Hours` | ~$57.60–59.51 per environment per month fixed, independent of traffic |
| COS-3 | Medium | Test environment runs 24×7 with the same endpoint set and its own RDS; Test RDS averaged 0.12 connections and 81k API requests in Oct | CloudWatch RDS/API Gateway metrics (§5) | Roughly half of the endpoint spend plus a DB instance is spent on a low-traffic environment |
| COS-4 | Medium | No activated cost-allocation tags and resource-level CE is disabled (AccessDenied), so cost cannot be split by environment or workload in AWS | `ce get-tags` → empty; `GetCostAndUsageWithResources` AccessDenied; the payer account (same organisation) can enable both [OWNER-CONFIRMED, 08 Q-28] | Per-environment and per-workload cost is only estimable [INFERRED] |
| COS-5 | Medium | Unrelated Horilla HR workload (EC2 + RDS + secret + public IPv4), out of Sabeel's scope [OWNER-CONFIRMED, 08 Q-20], runs in the same account, in the default VPC, since 2026-10-29 | `ec2 describe-instances`, `rds describe-db-instances` | ~$35.60/month projected [INFERRED]; mixes with Sabeel cost and draws on the same credits |
| COS-6 | Low | All 125 CloudWatch log groups have unlimited retention; 63 Lambda log groups have no matching function (leftovers from `sabeel-*`, `dev-*`, `non-prod-*` and replaced Test/Prod functions) | `logs describe-log-groups`, `lambda list-functions` | Currently ~$0.01/month storage; grows unbounded |
| COS-7 | Low | CloudWatch vended-log ingestion of 7–10 GB/month from the Lambda services, with full-event logging on 8 school Lambdas (08 R-6) | CE `VendedLog-Bytes`; source [OWNER-CONFIRMED, 08 Q-29] | $1.25–2.61/month; the only variable CloudWatch cost |
| COS-8 | Low | Amplify SSR compute is volatile (Aug $1.97 → Sep $6.39 → Oct $5.77) and tracks request count | CE Amplify usage types | Small absolute cost; scales with traffic |

## Open Questions

| # | Question | Why it matters |
|---|---|---|
| 1 | Credits are $2,000 a year [OWNER-CONFIRMED, 08 Q-27]. Remaining: when does the yearly credit renew, and what is the current balance? Not available through CE; Billing/Credits console not queried | Determines whether the projected ≈ $2,366/year gross is covered (COS-1) |

Questions 2–9 were resolved on 2026-11-12 (08 Q-20, Q-28, Q-29, Q-30; R-16, R-17). Question 6 (Amplify split by branch) was dropped: not available per branch (08 §8).

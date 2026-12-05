# 01 – As-Is Architecture (prod)

Scope: the `prod` environment, stack `Membership-Module-Prod-Env`, region `us-east-1`, profile `sabeel` (account ID omitted on purpose).
Method: SAM `template.yaml` + `samconfig.toml [prod]` + read-only AWS `describe/list/get` calls (2026-11-11) + static code reading. Tests are ignored.
Labels: [CONFIRMED] seen directly · [INFERRED] deduced (source stated) · [OWNER-CONFIRMED] owner answer in [08-answers.md](08-answers.md) (Q-n / R-n cited) · [UNKNOWN] → Open Questions. Evidence uses `template.yaml:LINE`, `path:LINE`, resource names, or the command family used (`cfn`, `lambda`, `apigateway`, `dynamodb`, `rds`, `ec2`, `cognito-idp`, `s3api`, `events`, `sqs`, `sesv2`, `logs`, `wafv2`, `cloudwatch`, `resourcegroupstaggingapi`, `amplify`).
Review pass 2026-11-11: facts re-read from AWS/Stripe during the cross-document review are marked "(re-checked)".

## 0. Summary

| Item | Value | Evidence |
|---|---|---|
| Stack status | `UPDATE_COMPLETE`, 301 resources (187 Lambda permissions, 32 functions, 32 IAM roles, 16 DynamoDB tables) [CONFIRMED] | `cfn list-stack-resources` |
| Compute | 32 Lambda functions: Python 3.12 (11), Python 3.13 (20), Node.js 20 (1). No containers, no EC2 in the stack [CONFIRMED] | `lambda get-function-configuration` |
| API | ONE REST API (edge-optimized) `prod-users-api` (`uvk15slksj`), stages `dev` and `Stage`, 179 non-OPTIONS methods, Cognito authorizer `JwtAuthorizer` [CONFIRMED] | `apigateway get-rest-api/get-stages/get-export` |
| Data | 16 DynamoDB tables (on-demand) + 1 RDS PostgreSQL 16.4 (`db.t4g.micro`, single-AZ) + 1 S3 content bucket [CONFIRMED] | `dynamodb describe-table`, `rds describe-db-instances` |
| Auth | Cognito user pool `Sabeel User Pool` that exists **outside** this stack (`ExistingUserPoolId`); roles live in DynamoDB `prod-users.role`, not Cognito groups [CONFIRMED] | `samconfig.toml [prod]`, `cognito-idp list-groups` (none), `user/app.py` via code review |
| Payments | 3 Stripe accounts (donations, programs, schools). Secret keys are stored KMS-encrypted in DynamoDB `prod-payment-accounts`; the account is chosen by an `account_name` string [CONFIRMED] | `payment_account/app.py:47-62`, `checkout/app.py:58-67` |
| Messaging | SQS `PlacementQueue` (+DLQ), DynamoDB Stream, 3 EventBridge schedules, SES. No SNS, Step Functions, CloudFront, WAF, alarms [CONFIRMED] | `sqs list-queues`, `sns list-topics` (empty), `wafv2 list-web-acls` (empty), `cloudwatch describe-alarms` (0) |
| Front end | AWS Amplify app `Sabeel-Platform` (`WEB_COMPUTE`, i.e. server-rendered), custom domain `portal.sabeelcenter.ca`; branch `main` (PRODUCTION) uses the app-level setting `NEXT_PUBLIC_API_URL` = prod API on stage `dev` and the prod user pool; branch `dev` points at `test-users-api`. Not part of this stack or repo [CONFIRMED] (re-checked). The portal is the only API client [OWNER-CONFIRMED, 08 Q-21] | `amplify list-apps/list-branches/list-domain-associations/get-app/get-branch` (variable names and the two non-secret URL/pool values only) |
| Networking | One VPC `10.30.0.0/16`, 2 private subnets, **no NAT, no IGW**, 6 VPC endpoints. Only 9 school/auth Lambdas are in the VPC [CONFIRMED] | `ec2 describe-*`, `template.yaml:67-286` |

## 1. Service map

```mermaid
flowchart LR
  Client["Portal: Next.js on AWS Amplify (portal.sabeelcenter.ca)"]
  Email["Email recipients"]
  GiveWP["WordPress GiveWP listener (outside AWS, out of rebuild scope; issues its own receipts)"]
  Operator["Operator (manual)"]

  subgraph STRIPE["Stripe accounts"]
    StripeD["stripe-donations"]
    StripeP["stripe-programs"]
    StripeS["stripe-schools"]
  end

  subgraph AWS["AWS us-east-1 (prod)"]
    Cognito["Cognito user pool (unmanaged by stack)"]
    PreSignUp["PreSignUpTrigger"]
    PostConf["PostConfirmationTrigger"]
    PostAuth["PostAuthenticationTrigger (VPC)"]
    APIGW["API Gateway REST prod-users-api"]
    UsersCat["Users, References, Polls, Announcements, RamadanConfig, Categories, Partners, Products Lambdas"]
    Pay["Checkout, Subscription, Membership, CustomerAccounts, PaymentAccounts, ScheduledDonation Lambdas"]
    MemApp["MembershipApplications Lambda"]
    WebhookFn["Webhook Lambda (donations, programs)"]
    TaxReceipt["TaxReceipt Lambda (Node 20)"]
    DonSched["DonationScheduler Lambda"]
    PollSched["PollScheduler Lambda"]
    EB["EventBridge 3 cron rules"]
    SchoolAPI["Identity, ClassroomEnrollment, StudentApplication, Financial Lambdas (VPC)"]
    StripeSvc["StripeService Lambda"]
    BookFee["BookFeeCheckout Lambda"]
    SchoolHook["StripeWebhook Lambda (VPC)"]
    Scanner["SubscriptionScanner Lambda (VPC)"]
    Placement["PlacementProcessor Lambda (VPC)"]
    Migrate["Migrate Lambda (VPC)"]
    SQS["SQS PlacementQueue + DLQ"]
    DDB[("DynamoDB 16 tables")]
    RDS[("RDS PostgreSQL schooldb")]
    S3[("S3 content bucket")]
    KMS["KMS payment-keys key"]
    SES["SES"]
  end

  Client -->|"credentials via Cognito SRP / hosted UI"| Cognito
  Client -->|"JSON request + JWT via HTTPS REST"| APIGW
  Cognito -->|"token validation via Cognito authorizer"| APIGW
  Cognito -->|"phone number via PreSignUp trigger"| PreSignUp
  PreSignUp -->|"ListUsers via SDK"| Cognito
  Cognito -->|"new user attributes via PostConfirmation trigger"| PostConf
  PostConf -->|"user item via DynamoDB PutItem"| DDB
  Cognito -->|"user email via PostAuthentication trigger"| PostAuth
  PostAuth -->|"parent row via SQL"| RDS

  APIGW -->|"proxy event via Lambda invoke"| UsersCat
  APIGW -->|"proxy event via Lambda invoke"| Pay
  APIGW -->|"proxy event via Lambda invoke"| MemApp
  APIGW -->|"proxy event via Lambda invoke"| SchoolAPI
  APIGW -->|"signed Stripe event via Lambda invoke"| WebhookFn
  APIGW -->|"signed Stripe event via Lambda invoke"| SchoolHook
  APIGW -->|"receipt requests via Lambda invoke"| TaxReceipt

  UsersCat -->|"users, products, polls, partners items via DynamoDB SDK"| DDB
  UsersCat -->|"banner and logo objects via S3 copy, delete, presigned PUT"| S3
  UsersCat -->|"product and price via Stripe API"| STRIPE
  Client -->|"image and document upload via presigned S3 URL"| S3
  Pay -->|"checkout, portal, subscription changes via Stripe API"| STRIPE
  Pay -->|"payment-account, customer, subscription items via DynamoDB SDK"| DDB
  Pay -->|"encrypted Stripe keys via KMS Decrypt/Encrypt"| KMS

  DDB -->|"application INSERT/MODIFY records via DynamoDB Stream"| MemApp
  MemApp -->|"status email via SES SendEmail"| SES

  STRIPE -->|"subscription, checkout, invoice events via signed webhook"| APIGW
  STRIPE -->|"payment_intent and subscription events via webhook"| GiveWP
  WebhookFn -->|"membership, subscription, product stats via DynamoDB SDK"| DDB
  WebhookFn -->|"donation details JSON via async Lambda invoke"| TaxReceipt
  EB -->|"daily 01:00 UTC via EventBridge rule"| DonSched
  EB -->|"daily 10:00 UTC via EventBridge rule"| PollSched
  EB -->|"daily 07:00 UTC via EventBridge rule"| Scanner
  DonSched -->|"off-session PaymentIntent via Stripe API"| STRIPE
  DonSched -->|"donation details JSON via async Lambda invoke"| TaxReceipt
  DonSched -->|"failure notice via SES SendEmail"| SES
  DonSched -->|"schedule status via DynamoDB SDK"| DDB
  PollSched -->|"poll status via DynamoDB SDK"| DDB
  TaxReceipt -->|"receipt PDF email via SES SendRawEmail"| SES
  TaxReceipt -->|"receipt record via DynamoDB SDK"| DDB
  Cognito -->|"verification link email via SES (DEVELOPER sending)"| SES
  Client -.->|"support email via SES SMTP endpoint (inferred from Amplify settings)"| SES
  SES -->|"emails via SMTP delivery"| Email

  SchoolAPI -->|"school entities via SQL"| RDS
  SchoolAPI -->|"role lookup via DynamoDB GetItem; role add/remove via UpdateItem"| DDB
  SchoolAPI -->|"action + payload JSON via sync Lambda invoke"| StripeSvc
  SchoolAPI -->|"book fee id and amount via sync Lambda invoke"| BookFee
  SchoolAPI -->|"program_id via SQS SendMessage"| SQS
  SchoolAPI -->|"aid documents via presigned S3 URL"| S3
  SchoolAPI -->|"application, aid, cancellation emails via SES SendEmail"| SES
  SQS -->|"program_id via SQS event source mapping"| Placement
  Placement -->|"enrollments via SQL"| RDS
  StripeSvc -->|"customers, subscriptions, charges via Stripe API"| StripeS
  StripeSvc -->|"customer ids and keys via DynamoDB SDK and KMS"| DDB
  BookFee -->|"checkout session via Stripe API"| StripeS
  SchoolHook -->|"subscription and book fee status via SQL"| RDS
  SchoolHook -->|"webhook secret ciphertext via KMS Decrypt"| KMS
  SchoolHook -->|"schools payment-account item via DynamoDB GetItem"| DDB
  Scanner -->|"due subscriptions via SQL"| RDS
  Scanner -->|"create/cancel subscription via sync Lambda invoke"| StripeSvc
  Operator -->|"action upgrade/downgrade via manual Lambda invoke"| Migrate
  Migrate -->|"Alembic DDL via SQL"| RDS
```

Diagram notes: edges to the `Stripe accounts` box mean "the account is selected at runtime by `account_name`". Only `StripeSvc`, `BookFee` and the school webhook are hard-wired to the `schools` account (`stripe_service/app.py:26`, `book_fee_checkout/app.py:17`, `stripe_webhook/app.py:49`). The GiveWP site is a separate WordPress system, out of scope for the rebuild, and issues CRA receipts for its own donations [OWNER-CONFIRMED, 08 Q-2, Q-3].

## 2. Services

| Service | Resource names | Purpose | Key config | Evidence |
|---|---|---|---|---|
| API Gateway (REST) | `prod-users-api` (`uvk15slksj`), stages `dev`, `Stage`; authorizer `JwtAuthorizer` | Single public entry point for all Lambdas | Edge-optimized; Cognito authorizer on `Authorization` header for 164 of 297 methods incl. OPTIONS (default); 15 non-OPTIONS methods are public; no WAF, no usage plans, no access logs, tracing off, no method throttling; CORS `*`. Stage `Stage` had 0 requests in 30 days vs 250,862 on `dev` [CONFIRMED, 08 R-5]. The authorizer accepts the Cognito ID token (no scopes on any operation) [CONFIRMED, 08 R-7] | `apigateway get-rest-api/get-authorizers/get-stages/get-stage`, `wafv2 list-web-acls`, `template.yaml:2032-2051` |
| Cognito | pool `Sabeel User Pool` (`us-east-1_Ndzt4WujZ`), client `Sabeel Platform`, domain `us-east-1ndzt4wujz` | Sign-up/in for portal users | ~341 users; MFA OFF; email username; min password 8; **no groups**; client: no secret, auth code flow, flows `USER_AUTH`, `USER_SRP_AUTH`, `REFRESH_TOKEN_AUTH`; ID/access 60 min, refresh validity 5 (unit not returned; days by default [INFERRED]); triggers PreSignUp, PostConfirmation, PostAuthentication attached; PostConfirmation/PostAuthentication not attached by this repo's IaC [CONFIRMED], so presumably by hand [INFERRED, 08 R-1]; case-insensitive usernames (`CaseSensitive=false`) [CONFIRMED, 08 R-13]; roles are assigned only by an Admin (through the API or by editing `prod-users`) [OWNER-CONFIRMED, 08 Q-13; conflicts with code, see ARC-2] | `cognito-idp describe-user-pool(-client)`, `list-groups`; `samconfig.toml [prod]` |
| Lambda – catalog/community | `UsersFunction`, `ReferencesFunction`, `PollsFunction`, `PollSchedulerFunction`, `AnnouncementsFunction`, `RamadanConfigFunction`, `CategoriesFunction`, `PartnersFunction`, `ProductFunction` | Users, community content, catalog | py3.13, 128 MB, 3 s (Product 10 s); not in VPC; DynamoDB CRUD policies | `lambda get-function-configuration`, `template.yaml:2053-2430, 2693-2860` |
| Lambda – payments (legacy) | `CheckoutFunction`, `SubscriptionFunction`, `MembershipFunction`, `CustomerAccountsFunction`, `PaymentAccountsFunction`, `ScheduledDonationFunction`, `MembershipApplicationsFunction`, `WebhookFunction`, `DonationSchedulerFunction`, `TaxReceiptFunction` | Donations, memberships, subscriptions, Stripe account store, receipts | py3.13 (TaxReceipt Node 20, 512 MB); 128 MB; 3 s default (Checkout 20 s, Scheduler 300 s, TaxReceipt 30 s); KMS decrypt for Stripe keys | same + `template.yaml:2109-3125` |
| Lambda – school API | `IdentityServiceFunction`, `ClassroomEnrollmentServiceFunction`, `StudentApplicationServiceFunction`, `FinancialServiceFunction` | School admissions, enrollment, aid, book fees, cancellations | py3.12, 256 MB, 30–60 s; **VPC**, shared SG `LambdaSecurityGroup`; layers common + school-models | `lambda get-function-configuration`, `template.yaml:412-1156` |
| Lambda – school Stripe/async | `StripeServiceFunction`, `BookFeeCheckoutFunction` (non-VPC, 128 MB, 20 s); `StripeWebhookFunction` (VPC, 29 s); `SubscriptionScannerFunction` (VPC, 60 s); `PlacementProcessorFunction` (VPC, 60 s); `MigrateFunction` (VPC, 60 s) | Stripe calls for the school, webhook sink, daily jobs, queue worker, DB migrations | `StripeService`/`BookFee` are non-VPC so they can reach Stripe (no NAT) | `template.yaml:331-410, 1211-1380` |
| Lambda – Cognito triggers | `PreSignUpTrigger`, `PostConfirmationTrigger`, `PostAuthenticationTrigger` (VPC, py3.12) | Phone uniqueness, create DynamoDB user, ensure RDS `parent` row | 3 s timeout each | `template.yaml:3126-3208` |
| Lambda layers | `prod-common-layer` (pydantic models only, `layers/common`), `prod-school-models-layer` (SQLModel models, `api_helpers.py`) | Shared code | `Retain` on both | `template.yaml:315, 1382` |
| DynamoDB | `prod-users`, `prod-subscriptions`, `prod-products`, `prod-payment-accounts`, `prod-customer-stripe-accounts`, `prod-membership-applications` (stream), `prod-cancellation-requests`, `prod-donation-schedules`, `prod-tax-receipts`, `prod-polls`, `prod-votes`, `prod-announcements`, `prod-categories`, `prod-partners`, `prod-references`, `prod-ramadan-config` | Operational data for all non-school features | All PAY_PER_REQUEST; **PITR disabled on all 16**; no deletion protection; no TTL; keys/GSIs per `template.yaml:1582-2030`; only `prod-membership-applications` has a stream (NEW_AND_OLD_IMAGES) | `dynamodb describe-table`, `describe-continuous-backups` |
| RDS | `membership-module-prod-env-dbinstance-okas43b0gvto` (database `schooldb`) | School system relational data (19 tables, 24 Alembic migrations) | PostgreSQL 16.4, `db.t4g.micro`, 20 GB gp3, single-AZ, encrypted, not public, backups 7 d, deletion protection, **no RDS Proxy**, no Performance Insights; SG allows 5432 only from `LambdaSecurityGroup`. Schema at Alembic head `0024` [OWNER-CONFIRMED, 08 Q-6]; a restore has never been tested [OWNER-CONFIRMED, 08 Q-26] | `rds describe-db-instances`, `describe-db-proxies` (none), `template.yaml:288-308` |
| S3 | `prod-sabeel-content-<account>` | Images (`products/`, `partners/`, `categories/`), temp uploads (`temp/…`), financial-aid documents (`private/users/<email>/financial_docs/`) | SSE-S3; versioning off; **no lifecycle**; **no event notifications**; BlockPublicPolicy/RestrictPublicBuckets false + bucket policy `s3:GetObject` to `*` on 3 prefixes; CORS `*` (PUT, GET) | `s3api get-*`, `template.yaml:1955-1987` |
| SQS | `…-PlacementQueue-ZI9NcubQY1td`, `…-PlacementQueueDLQ-4Zl3ev9355Wa` | Trigger waitlist placement per program | visibility 90 s, retention 4 d, SSE on, redrive after 5 receives to DLQ (14 d); consumer batch 5 with `ReportBatchItemFailures`; no DLQ alarm | `sqs get-queue-attributes`, `lambda get-event-source-mapping` |
| EventBridge | 3 rules (default bus): DonationScheduler `cron(0 1 * * ? *)`, SubscriptionScanner `cron(0 7 * * ? *)`, PollScheduler `cron(0 10 * * ? *)`; all ENABLED, no DLQ/retry policy on targets | Daily jobs | UTC times | `events describe-rule/list-targets-by-rule` |
| KMS | alias `sabeel-payment-keys` (customer-managed, enabled), passed in as parameter `PaymentKeysKmsKeyArn` | Encrypts Stripe secret keys/webhook secrets stored in DynamoDB | Key is not created by the template; symmetric, created 2026-02-17; **rotation disabled**; key policy has one statement (account root, `kms:*`), so access is governed by IAM only [CONFIRMED, 08 R-3: `kms get-key-rotation-status`, `get-key-policy`] | `kms describe-key`, `samconfig.toml [prod]` |
| SES | identities: domain `sabeelcenter.ca` (verified), 1 verified mailbox | All outbound email (application, school, receipt, scheduler); also Cognito verification emails (`EmailSendingAccount=DEVELOPER`) and, [INFERRED from the Amplify `SMTP_HOST` setting], portal support email through the SES SMTP endpoint | Production access ON; quota 50,000/day, 14/s; 27 sent in last 24 h; `ses:Send*` on `*` for 6 roles | `sesv2 list-email-identities/get-account`, IAM inline policies |
| VPC | `vpc-06198de907e92c473` `10.30.0.0/16`; subnets `10.30.1.0/24` (us-east-1a), `10.30.2.0/24` (us-east-1b); 1 route table | Private network for RDS + 9 Lambdas | No NAT, no IGW. Endpoints: S3 and DynamoDB (gateway); Lambda, SQS, KMS, SES-email (interface, private DNS). **No** endpoints for Cognito, STS, Secrets Manager, CloudWatch Logs. SGs: Lambda SG (no ingress, all egress), DB SG (5432 from Lambda SG), 4 endpoint SGs (443 from Lambda SG) | `ec2 describe-subnets/route-tables/vpc-endpoints/security-groups` |
| Secrets Manager / SSM | `StripeCredentials`, `horilla-hr/prod`; SSM: none | Not used by this stack's code [INFERRED: no `secretsmanager`/`ssm` calls found in app code; env vars list holds no secret names] | `StripeCredentials` last changed 2026-01-22, last accessed 2026-04-11 | `secretsmanager list-secrets/describe-secret`, `ssm describe-parameters` |
| CloudWatch | 33 Lambda log groups named for the prod stack (32 current functions + 1 leftover `…TestUtilityServiceFuncti…` group, 3 KB), retention "never expire", ~3.9 GB stored; 0 alarms; no API Gateway access log group (re-checked) | Logs only | Largest: IdentityService ≈ 1.12 GB, StudentApplicationService ≈ 0.93 GB, FinancialService ≈ 0.89 GB, ClassroomEnrollment ≈ 0.78 GB (together ≈ 3.7 of 3.9 GB). Cause: `log_event=True` on 8 school Lambdas logs every full event [INFERRED, 08 R-6]. The billed vended-log ingestion (06 §3) comes from the Lambda services [OWNER-CONFIRMED, 08 Q-29] | `logs describe-log-groups`, `cloudwatch describe-alarms` |
| AWS Amplify (outside the stack) | app `Sabeel-Platform`, branches `main` (PRODUCTION) and `dev`, domain `portal.sabeelcenter.ca` (prefixes `www`, `dev`) | Hosts the portal that calls this API | Platform `WEB_COMPUTE`; repository-connected, auto-build on both branches; app-level variables `NEXT_PUBLIC_API_URL` (= `https://uvk15slksj…/dev`), `NEXT_PUBLIC_COGNITO_USER_POOL_ID` (= prod pool), `NEXT_PUBLIC_COGNITO_CLIENT_ID`, `NEXT_PUBLIC_MEDIA_BASE_URL` (= prod content bucket), `NEXT_PUBLIC_AWS_REGION`, `SMTP_HOST` (= SES SMTP endpoint), `SMTP_PORT/SECURE/USER/PASS`, `SUPPORT_EMAIL_FROM` (secret values not read); branch `dev` overrides the API URL to `test-users-api` (`ri8a3zg7v9`) and another pool. Cost is in 06 §2 | `amplify list-apps`, `list-branches`, `list-domain-associations`, `get-app`, `get-branch` (re-checked) |
| Not present | CloudFront, SNS, Step Functions, HTTP APIs (apigatewayv2), RDS Proxy, WAF, NAT | – | – | `cloudfront list-distributions`, `sns list-topics`, `stepfunctions list-state-machines`, `apigatewayv2 get-apis` |

### 2.1 Lambda inventory (prod, deployed)

| Function (logical ID) | Runtime | Mem MB | Timeout s | VPC | Trigger | Layers | Role policies beyond logging (summary) |
|---|---|---|---|---|---|---|---|
| AnnouncementsFunction | py3.13 | 128 | 3 | – | API (6 routes) | common | DDB CRUD announcements |
| BookFeeCheckoutFunction | py3.12 | 128 | 20 | – | Lambda invoke only | common | DDB read payment-accounts, CRUD customer-accounts, KMS decrypt |
| CategoriesFunction | py3.13 | 128 | 3 | – | API (6) | common | DDB CRUD categories, read users; S3 `categories/*`, `temp/category-banners/*` |
| CheckoutFunction | py3.13 | 128 | 20 | – | API (5) | common | DDB read payment-accounts, users; CRUD customer-accounts; KMS decrypt |
| ClassroomEnrollmentServiceFunction | py3.12 | 256 | 30 | yes | API (41) | common, school-models | DDB read users; SQS send; invoke StripeService |
| CustomerAccountsFunction | py3.13 | 128 | 3 | – | API (5) | common | DDB CRUD customer-accounts |
| DonationSchedulerFunction | py3.13 | 128 | 300 | – | EventBridge 01:00 UTC | common | DDB CRUD schedules, read accounts/users; KMS decrypt; invoke TaxReceipt; SES `*` |
| FinancialServiceFunction | py3.12 | 256 | 30 | yes | API (26) | common, school-models | DDB read users; S3 `private/users/*/financial_docs/*` + ListBucket on whole bucket; invoke BookFeeCheckout, StripeService; SES `*` |
| IdentityServiceFunction | py3.12 | 256 | 60 | yes | API (11) | common, school-models | DDB CRUD users |
| MembershipApplicationsFunction | py3.13 | 128 | 3 | – | API (4) + DynamoDB Stream | common | DDB CRUD applications, read users; stream read; SES `*` |
| MembershipFunction | py3.13 | 128 | 3 | – | API (4) | common | DDB CRUD products, read users/accounts; KMS decrypt |
| MigrateFunction | py3.12 | 256 | 60 | yes | manual invoke | common, school-models | none |
| PartnersFunction | py3.13 | 128 | 3 | – | API (6) | common | DDB CRUD partners; S3 `partners/*`; KMS decrypt |
| PaymentAccountsFunction | py3.13 | 128 | 3 | – | API (6) | common | DDB CRUD payment-accounts; KMS Encrypt/Decrypt/GenerateDataKey |
| PlacementProcessorFunction | py3.12 | 256 | 60 | yes | SQS (batch 5) | common, school-models | SQS consume |
| PollSchedulerFunction | py3.13 | 128 | 3 | – | EventBridge 10:00 UTC | common | DDB CRUD polls |
| PollsFunction | py3.13 | 128 | 3 | – | API (7) | common | DDB CRUD polls, votes; read users |
| PostAuthenticationTrigger | py3.12 | 128 | 3 | yes | Cognito | common, school-models | none |
| PostConfirmationTrigger | py3.13 | 128 | 3 | – | Cognito | common | DDB CRUD users |
| PreSignUpTrigger | py3.13 | 128 | 3 | – | Cognito (attached manually) | common | `cognito-idp:ListUsers` on the pool |
| ProductFunction | py3.13 | 128 | 10 | – | API (7) | common | DDB CRUD products, categories; read accounts/users/partners; KMS decrypt; S3 `products/*`, `temp/product-banners/*` |
| RamadanConfigFunction | py3.13 | 128 | 3 | – | API (4) | common | DDB CRUD ramadan-config, read users |
| ReferencesFunction | py3.13 | 128 | 3 | – | API (4) | common | DDB CRUD references |
| ScheduledDonationFunction | py3.13 | 128 | 3 | – | API (3) | common | DDB CRUD schedules, read accounts/customers; KMS decrypt |
| StripeServiceFunction | py3.12 | 128 | 20 | – | Lambda invoke only | common | same as BookFeeCheckout |
| StripeWebhookFunction | py3.12 | 256 | 29 | yes | API `POST /v1/webhook/school` (public) | common, school-models | DDB read payment-accounts; KMS decrypt |
| StudentApplicationServiceFunction | py3.12 | 256 | 30 | yes | API (16) | common, school-models | DDB read users; SQS send; invoke StripeService; SES `*` |
| SubscriptionFunction | py3.13 | 128 | 3 | – | API (7) | common | DDB CRUD users/cancellations/applications/subscriptions, read accounts/customers; KMS decrypt; SES `*` |
| SubscriptionScannerFunction | py3.12 | 256 | 60 | yes | EventBridge 07:00 UTC | common, school-models | invoke StripeService |
| TaxReceiptFunction | nodejs20.x | 512 | 30 | – | API (2) + Lambda invoke | common (Python layer on a Node function) | DDB CRUD tax-receipts; SES `*` |
| UsersFunction | py3.13 | 128 | 3 | – | API (7) | common | DDB CRUD users |
| WebhookFunction | py3.13 | 128 | 3 | – | API `POST /v1/webhook/{accountName}` (public) | common | DDB read payment-accounts, CRUD users/applications/subscriptions/products; KMS decrypt; invoke TaxReceipt |

Evidence: `lambda get-function-configuration` (runtime, memory, timeout, VPC, layers, no reserved concurrency, no DLQ, tracing PassThrough on all 32), `iam list-role-policies/get-role-policy` (wildcard-resource statements exist only for `ses:SendEmail/SendRawEmail` on 6 roles), `template.yaml` per-function lines. Deployed environment-variable **names** equal the names in the template for all 32 functions [CONFIRMED]; values were not read.

### 2.2 Environment variable names (grouped)

| Group | Names | Functions |
|---|---|---|
| Postgres | `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Migrate, PlacementProcessor, ClassroomEnrollment, StudentApplication, Identity, Financial, StripeWebhook, SubscriptionScanner, PostAuthentication |
| DynamoDB table refs | `USERS_TABLE`, `PAYMENT_ACCOUNTS_TABLE`, `CUSTOMER_STRIPE_ACCOUNTS_TABLE`, `PRODUCTS_TABLE`, `CATEGORIES_TABLE`, `PARTNERS_TABLE`, `APPLICATIONS_TABLE`, `SUBSCRIPTIONS_TABLE`, `CANCELLATION_REQUESTS_TABLE`, `DONATION_SCHEDULES_TABLE`, `TAX_RECEIPTS_TABLE`, `POLLS_TABLE`, `VOTES_TABLE`, `ANNOUNCEMENTS_TABLE`, `REFERENCES_TABLE`, `RAMADAN_CONFIG_TABLE` | per domain |
| Stripe/KMS | `KMS_KEY_ARN`, `USE_TEST_MODE` | Checkout, Membership, PaymentAccounts, Product, Partners (KMS only), Subscription, ScheduledDonation, DonationScheduler, Webhook, StripeService, BookFeeCheckout |
| Inter-service | `STRIPE_SERVICE_FUNCTION_NAME`, `BOOK_FEE_CHECKOUT_FUNCTION_NAME`, `TAX_RECEIPT_FUNCTION_NAME`, `PLACEMENT_QUEUE_URL` | school API, scanner, webhook, schedulers |
| Storage | `CONTENT_BUCKET` | Categories, Partners, Product, Financial |
| Email | `SES_SENDER`, `SES_FROM_EMAIL`, `ADMIN_EMAIL` | StudentApplication, Financial, MembershipApplications, Subscription, TaxReceipt, DonationScheduler |
| Receipt branding | `CHARITY_NAME`, `CHARITY_ADDRESS`, `CHARITY_CITY`, `CHARITY_STATE`, `CHARITY_ZIP`, `CHARITY_CRA`, `SIGNATORY_NAME`, `SIGNATORY_TITLE`, `CHARITY_LOGO_URL`, `CHARITY_SIGNATURE_URL` | TaxReceipt |

### 2.3 Drift (deployed vs template, and resources outside any template)

| # | Finding | Type | Evidence |
|---|---|---|---|
| D-1 | API Gateway has a stage `Stage` that is not a stack resource (stack contains only `MyApidevStage` = `dev`); both stages point to deployment `2k5nqi` [CONFIRMED] | DRIFT | `apigateway get-stages` vs `cfn list-stack-resources` |
| D-2 | `POST /v1/admin/student_applications/{application_id}/financial-aid` is deployed on `StudentApplicationServiceFunction` but has no event in `template.yaml` and no route in the function code (only comments mention "financial-aid"). Deployed: 179 non-OPTIONS methods; template: 182 events − 2 OPTIONS − 2 test-utility (non-prod) = 178 [CONFIRMED]. It is an `AWS_PROXY` integration with the Cognito authorizer; with no matching route, calls land on the router's not-found response [INFERRED, 08 R-4]. Creator not visible | DRIFT | `apigateway get-export --parameters extensions=integrations` vs `template.yaml` Path/Method scan; `grep` of `student_application_service/app.py` |
| D-3 | `prod-users` GSI is `phone-number-index` on `phone_number` (non-prod shape). `template.yaml:1607-1633` says prod must use `phone-index` on `phonenumber`. `scripts/fix_prod_users_gsi.py` exists to apply this change out of band [CONFIRMED deployed shape; the script is the likely cause, INFERRED] | DRIFT | `dynamodb describe-table prod-users`; `template.yaml:1589-1633` |
| D-4 | Cognito pool, client and domain are not stack resources (prod uses `ExistingUserPoolId`). All three triggers are attached on the pool, but the template only wires PostConfirmation/PostAuthentication for a pool it creates; PreSignUp is attached by `scripts/attach-presignup-trigger.sh`, PostConfirmation/PostAuthentication attachment is not described anywhere in the repo for the existing pool (the pool resource carrying `LambdaConfig` exists only when `CreateUserPool` is true, `template.yaml:1397-1398, 1541-1543`) [CONFIRMED trigger set; manual attachment INFERRED, 08 R-1] | DRIFT | `cognito-idp describe-user-pool`; `template.yaml:1541-1543` |
| D-5 | Deployed client `Sabeel Platform` allows `ALLOW_USER_AUTH` and auth-code OAuth; the template client has no OAuth flows and never `USER_AUTH` [CONFIRMED] | DRIFT | `describe-user-pool-client` vs `template.yaml:1552-1573` |
| D-6 | KMS key `alias/sabeel-payment-keys`, SES identities, SAM artifact bucket/stack (`aws-sam-cli-managed-default`) are referenced or used but not created by this template | Out-of-template (expected) | `kms list-aliases`, `sesv2 list-email-identities`, `cloudformation list-stacks` |
| D-7 | Unrelated workload in the same account: RDS `horilla-hr-db` (own VPC, PostgreSQL 16.15, daily snapshots), 1 EC2 instance, 1 Elastic IP, 1 EBS volume, instance profile `horilla-hr-ec2-profile`, security groups, subnet group `horilla-db-subnets`, secret `horilla-hr/prod`. Out of Sabeel's scope: a separate project sharing the account [OWNER-CONFIRMED, 08 Q-20] | Out-of-template | `resourcegroupstaggingapi get-resources`, `rds describe-db-instances` |
| D-8 | Secret `StripeCredentials` exists but no code or env var references it (Stripe keys come from DynamoDB) [INFERRED from code scan]. Last accessed 2026-04-11, last changed 2026-01-22, no rotation [CONFIRMED metadata, 08 R-2] | Orphan [INFERRED] | `secretsmanager list-secrets`, `describe-secret` (value not read) |
| D-9 | A parallel `Membership-Module-Test-Env` stack (functions, tables, RDS, API `test-users-api`, pool) lives in the same account and region | Environment co-location | `cfn list-stacks`, `apigateway get-rest-apis` |
| D-10 | Stripe webhook endpoints target `…/dev/v1/webhook/{donations\|programs\|school}` on the **prod** API; programs endpoint was `disabled` on 2026-11-11 and is `enabled` on 2026-11-12 [CONFIRMED, `stripe webhook_endpoints list`]: Stripe disabled it automatically after constant event failures and the owner re-enabled it [OWNER-CONFIRMED, 08 Q-1]; 4 more legacy endpoints on `stripe-schools` (Bubble.io) are disabled; `stripe-donations` has a second enabled endpoint to a WordPress GiveWP listener (outside AWS) [CONFIRMED] | Cross-system | `GetWebhookEndpoints` on the three Stripe MCP servers |
| D-11 | CloudFormation drift detection was **not** run (it starts an operation; outside "describe/list only"). `StackDriftStatus` = `NOT_CHECKED`. Property-level drift not assessed beyond the checks above | Not assessed | `cfn describe-stacks` |

No drift found in: Lambda runtime/memory/timeout/VPC/layers (32/32 match), Lambda environment-variable names, DynamoDB keys and GSIs (other than D-3), RDS class/version/AZ/encryption, SQS settings, EventBridge schedules, 15 public methods (match the 15 `Authorizer: NONE` events minus 2 OPTIONS).

## 3. Data flows

| # | From | To | Data | Mechanism | Sync/Async | Evidence |
|---|---|---|---|---|---|---|
| 1 | Client | API Gateway | JSON request + Cognito ID token [CONFIRMED, 08 R-7] | HTTPS REST, `Authorization` header | Sync | `template.yaml:2032-2051`; `apigateway get-authorizers` |
| 2 | API Gateway | Cognito | JWT validation | Cognito User Pools authorizer | Sync | `apigateway get-authorizers` |
| 3 | API Gateway | any API Lambda | API Gateway proxy event (claims in `requestContext.authorizer.claims`) | Lambda proxy invoke | Sync (29 s API limit) | `get-export` integrations |
| 4 | Cognito | PreSignUpTrigger | phone number from attributes/validation data | Cognito trigger | Sync | `PreSignUpTrigger/app.py:63-86` |
| 5 | PreSignUpTrigger | Cognito | page-by-page user list (60/page) for phone match | `cognito-idp ListUsers` SDK | Sync | `PreSignUpTrigger/app.py:44-60` |
| 6 | Cognito | PostConfirmationTrigger → `prod-users` | new user profile (`email`, names, phone, `role:["User"]`, membership `none`, optional `custom:*` attributes) | Cognito trigger → DynamoDB PutItem | Sync | `PostConfirmationTrigger/app.py:64-72` |
| 7 | Cognito | PostAuthenticationTrigger → RDS `parent` | email → Parent row if absent | Cognito trigger → SQL (psycopg2) | Sync (every login) | `PostAuthenticationTrigger/app.py:21-30` |
| 8 | Legacy API Lambdas | DynamoDB | users, products, polls, votes, announcements, categories, partners, references, ramadan-config, applications, subscriptions, cancellation-requests, donation-schedules, tax-receipts, customer-stripe-accounts, payment-accounts | boto3 resource calls (via public endpoint or gateway endpoint) | Sync | per-module `app.py` |
| 9 | Every admin-guarded Lambda | `prod-users` | caller email → `role` list (admin check) | DynamoDB GetItem per request | Sync | `categories/app.py:95-116`, `school_models/api_helpers.py:71-102` |
| 10 | Categories, Partners, Product Lambdas | S3 | banner/logo objects | `copy_object` + `delete_object` (temp → final), `generate_presigned_url` (PUT, 300 s) | Sync | `categories/app.py:132-144, 401-411`, `partners/app.py:120-147`, `product/app.py:240-267, 867-910` |
| 11 | Client | S3 | image upload | HTTPS PUT to presigned URL | Sync | same as #10 |
| 12 | Financial Lambda | S3 / Client | financial-aid documents (`private/users/<email>/financial_docs/…`) | presigned PUT/GET (300 s), `list_objects_v2` | Sync | `financial_service/app.py:549-562, 782-785` |
| 13 | Checkout, Membership, Subscription, ScheduledDonation, DonationScheduler, Product, Webhook Lambdas | KMS | Stripe key ciphertext (base64) per request, no encryption context | `kms Decrypt` | Sync | `checkout/app.py:53-55`, `webhook/app.py:36-52` |
| 14 | PaymentAccounts Lambda | KMS | Stripe secret/public/webhook values | `kms Encrypt` / `Decrypt` per field | Sync | `payment_account/app.py:47-70` |
| 15 | Checkout Lambda | Stripe (account by `account_name`) | customer, embedded Checkout Session, SetupIntent, PaymentMethod list, billing-portal session | Stripe SDK over HTTPS | Sync | `checkout/app.py:79, 150, 190, 225, 260, 304` |
| 16 | Membership Lambda | Stripe | membership Product + recurring Price | Stripe SDK | Sync | `membership/app.py:225, 239, 260, 393` |
| 17 | Product Lambda | Stripe | Product with default price; Price changes; archive | Stripe SDK | Sync | `product/app.py:376-473, 529-759` |
| 18 | Subscription Lambda | Stripe | subscription list/cancel/modify; new Price for amount change | Stripe SDK | Sync | `subscription/app.py:88-517` |
| 19 | ScheduledDonation Lambda | Stripe | PaymentMethod ownership check | Stripe SDK | Sync | `scheduled_donation/app.py:73-136` |
| 20 | Stripe (donations, programs) | WebhookFunction | `customer.subscription.created/updated`, `checkout.session.completed`, `invoice.payment_succeeded` (subscribed); code also handles `customer.subscription.deleted`, `invoice.paid` (not subscribed on the donations endpoint) | HTTPS POST `/dev/v1/webhook/{accountName}`, signature verified (`construct_event`) | Async (Stripe retries on non-2xx) | `webhook/app.py:246-299`, Stripe `GetWebhookEndpoints` |
| 21 | WebhookFunction | `prod-users`, `prod-membership-applications`, `prod-subscriptions`, `prod-products` | membership type/dates/ID, application `COMPLETE`, subscription mirror, `total_raised`/`donor_count` | DynamoDB writes | Sync | `webhook/app.py:307-626` |
| 22 | WebhookFunction | TaxReceiptFunction | `operation=send_individual`, donor name/address, amount, `payment_intent_id`, account | Lambda invoke `InvocationType=Event` | Async | `webhook/app.py:55-67, 598-609` |
| 23 | DonationScheduler | Stripe | off-session `PaymentIntent` (CAD) for today's scheduled donation | Stripe SDK, no idempotency key | Sync | `donation_scheduler/app.py:186-193` |
| 24 | DonationScheduler | TaxReceiptFunction | same shape as #22 | Lambda invoke Event | Async | `donation_scheduler/app.py:89-99, 200-211` |
| 25 | DonationScheduler | SES → donor | failure notice incl. error text | `ses SendEmail` | Sync | `donation_scheduler/app.py:102-124` |
| 26 | TaxReceiptFunction | SES → donor; `prod-tax-receipts` | PDF receipt as raw email; receipt record (`receipt_id`, number, `payment_intent_id`, amount) | `SendRawEmail`; DynamoDB PutItem (in parallel) | Sync | `tax_receipt/app.ts:274-336` |
| 27 | Client | TaxReceiptFunction | `POST /v1/tax-receipt/aggregate` → yearly PDF by email; `GET /v1/tax-receipts` | API Gateway | Sync | `tax_receipt/app.ts:340-469` |
| 28 | `prod-membership-applications` | MembershipApplicationsFunction | INSERT/MODIFY images | DynamoDB Stream, TRIM_HORIZON, batch 10, retry = infinite, no bisect, no on-failure destination | Async | `lambda get-event-source-mapping`, `template.yaml:2686-2691` |
| 29 | MembershipApplicationsFunction | SES → applicant | status email | `SendEmail` (errors swallowed) | Sync inside async | `membership_application/app.py:66-177` |
| 30 | EventBridge | DonationScheduler / SubscriptionScanner / PollScheduler | schedule tick (empty input) | EventBridge cron rule | Async | `events list-targets-by-rule` |
| 31 | PollScheduler | `prod-polls` | draft→active→closed status changes | DynamoDB query + update | Sync | `poll/scheduler.py:10` |
| 32 | School API Lambdas | RDS | students, parents, programs, terms, classrooms, enrollments, applications, aid, book fees, cancellations, waitlist, attendance | SQLAlchemy/psycopg2 over TCP 5432, direct (no proxy) | Sync | `school_models/base.py:41-61` |
| 33 | School API Lambdas, Scanner | StripeServiceFunction | `{action, payload}`: `create_product`, `create_price_for_product`, `create_setup_intent`, `validate_and_attach_payment_method`, `create_subscription`, `update_subscription_discount`, `cancel_subscription`, `charge_book_fee` | Lambda invoke RequestResponse | Sync | `stripe_service/app.py:321-339`; callers per `school_system` report |
| 34 | FinancialServiceFunction | BookFeeCheckoutFunction | `{book_fee_id, email, amount_in_cents, return_url}` → Checkout URL | Lambda invoke RequestResponse | Sync | `financial_service/app.py:1198`, `book_fee_checkout/app.py:69` |
| 35 | StripeService, BookFeeCheckout | Stripe (`schools`) | customers, setup intents, subscriptions, coupons, payment intents, checkout sessions | Stripe SDK | Sync | `stripe_service/app.py:100-300`, `book_fee_checkout/app.py:95` |
| 36 | StripeService, BookFeeCheckout | `prod-payment-accounts`, `prod-customer-stripe-accounts` | key ciphertext read; customer-id writes | DynamoDB + KMS | Sync | `stripe_service/app.py:40-66` |
| 37 | Stripe (schools) | StripeWebhookFunction | `customer.subscription.created/updated`, `checkout.session.completed`, `payment_intent.succeeded/payment_failed` | HTTPS POST `/dev/v1/webhook/school`, signature verified | Async | `stripe_webhook/app.py:377-415` |
| 38 | StripeWebhookFunction | RDS | `Subscription` rows (sole writer), `BookFee` status | SQL | Sync | `stripe_webhook/app.py:95-330` |
| 39 | ClassroomEnrollment, StudentApplication Lambdas | SQS `PlacementQueue` | `{"program_id": uuid}` | `sqs SendMessage` | Async | `classroom_enrollment_service/app.py:98-108`, `student_application_service/app.py:123-133` |
| 40 | SQS | PlacementProcessor | same | Event source mapping, batch 5, partial batch failure, 5 receives → DLQ | Async | `template.yaml:398-405`, `sqs get-queue-attributes` |
| 41 | PlacementProcessor | RDS | `Enrollment` (PENDING_CONFIRMATION), `WaitlistEntry` PLACED | SQL, commit per entry | Sync | `placement_processor/app.py:28-135` |
| 42 | StudentApplication, Financial Lambdas | SES → parents, staff | submission/approval/rejection/aid/cancellation emails (staff recipients are hard-coded) | `SendEmail` via SES interface endpoint | Sync, best-effort | `student_application_service/app.py:63-68, 87`, `financial_service/app.py:104` |
| 43 | SubscriptionScanner | RDS; StripeService | due `PendingSubscription`; denied cancellations at term end → create/cancel subscription | SQL; Lambda invoke | Sync | `subscription_scanner/app.py:53-223` |
| 44 | Operator | MigrateFunction | `{action, target}` | manual `lambda invoke` | Sync | `db_migrations/app.py:6-28` |
| 45 | Stripe (donations) | external WordPress listener | payment_intent and subscription events | HTTPS webhook (outside AWS) | Async | Stripe `GetWebhookEndpoints` |
| 46 | Cognito | SES → end user | sign-up verification link (`CONFIRM_WITH_LINK`) from `no-reply@` | Cognito email configuration, `EmailSendingAccount=DEVELOPER` | Async | `cognito-idp describe-user-pool` (re-checked); `template.yaml:1399-1442` |
| 47 | Portal (Amplify) | SES SMTP endpoint | support email [INFERRED from Amplify settings `SMTP_HOST` = SES SMTP endpoint and `SUPPORT_EMAIL_FROM`; portal code not in repo] | SMTP | [UNKNOWN] | `amplify get-app` (variable names and host only) |

## 4. Auth flow

```mermaid
sequenceDiagram
  participant C as Client app
  participant CG as Cognito user pool
  participant AG as API Gateway (JwtAuthorizer)
  participant L as Lambda handler
  participant U as DynamoDB prod-users
  participant D as RDS / DynamoDB data
  C->>CG: SRP sign-in (email + password)
  CG-->>C: ID token, access token, refresh token
  CG->>CG: PostAuthentication trigger writes parent row to RDS
  C->>AG: Request + Authorization header (ID token)
  AG->>CG: Validate token (user pool authorizer)
  CG-->>AG: claims (email, ...)
  AG->>L: Proxy event with requestContext.authorizer.claims
  L->>U: GetItem by claims.email, read role list
  U-->>L: role list (e.g. Admin, SchoolAdmin, Teacher, User)
  L->>L: Allow or return 401/403 (no Cognito groups or scopes used)
  L->>D: Read or write data
  D-->>L: Result
  L-->>AG: JSON response
  AG-->>C: Response
```

Facts: authorizer type `COGNITO_USER_POOLS` on the `Authorization` header (`apigateway get-authorizers`); roles come from DynamoDB (`school_models/api_helpers.py:71-102`, `categories/app.py:95-116`); the user pool has no groups (`cognito-idp list-groups`); legacy modules mostly skip the role lookup and trust the email in the request (see 02-api-endpoints.md).

## 5. Issues

| ID | Severity | Issue | Evidence | Impact |
|---|---|---|---|---|
| ARC-1 | Critical | Public (no-auth) payment-account routes return decrypted Stripe secret keys and webhook secrets; `log_event=True` also writes those secrets to CloudWatch on create/update | `apigateway get-export` (3 public routes: `GET /v1/payment-accounts`, `GET /v1/payment-account/{accountName}`, `/public-key`); `payment_account/app.py:94-112, 220`; `template.yaml:2894-2916` | Anyone on the internet who calls the API can obtain live Stripe secret keys for all three accounts |
| ARC-2 | High | Authorization is hand-rolled in each Lambda, based on a DynamoDB `role` attribute; no Cognito groups; many routes have no check at all; `Teacher`/`Accounting` pass the "admin" check on all school admin routes, including role management | `cognito-idp list-groups` (none); `school_models/api_helpers.py:29, 95-102`; `identity_service/app.py:534`; 02-api-endpoints.md Issues | Privilege escalation and cross-user data access across the API. The owner states only an Admin assigns roles [OWNER-CONFIRMED, 08 Q-13]; the code does not enforce that (conflict C-2 in 08) |
| ARC-3 | High | DB master password is a CFN parameter injected as a plaintext Lambda env var into 9 functions, and `samconfig.toml` (git-tracked) holds the dev/prod DB passwords in clear text | `template.yaml:27-34, 353, 397, 437, 729, 869, 964, 1310, 1366, 3197`; `git ls-files samconfig.toml` lists it | Secret exposure via console/`GetFunctionConfiguration`/repo history; single shared master user |
| ARC-4 | High | No RDS Proxy; 9 VPC Lambdas open pooled connections (default pool 5+10) to one `db.t4g.micro` single-AZ instance; `PostAuthentication` opens one on every login; no reserved concurrency anywhere; SQS consumer has no max concurrency | `rds describe-db-proxies` (none); `school_models/base.py:53-57`; `template.yaml:288-308, 399-405` | Connection exhaustion under login or burst load; single point of failure |
| ARC-5 | High | Data-protection posture: PITR disabled on all 16 prod DynamoDB tables; 15 of 16 have `DeletionPolicy` Delete (payments, subscriptions, receipts, accounts); no deletion protection | `dynamodb describe-continuous-backups`; `template.yaml:1635-2030` | A bad deploy or script (e.g. `scripts/clear_prod_tables.py`) can destroy financial records without recovery |
| ARC-6 | High | No retry/failure handling on async paths: DynamoDB Stream mapping retries forever (`MaximumRetryAttempts=-1`, no bisect, no on-failure destination); TaxReceipt async invokes have no DLQ or destination; EventBridge targets have no DLQ; no alarms (0) anywhere | `lambda get-event-source-mapping`; `lambda list-function-event-invoke-configs` (empty); `cloudwatch describe-alarms` | A poison application record blocks the shard indefinitely; failed receipts/charges/emails are lost silently |
| ARC-7 | High | Stripe webhook handling: programs endpoint was auto-disabled by Stripe after constant event failures and re-enabled by the owner [OWNER-CONFIRMED, 08 Q-1], but it still subscribes to `customer.subscription.updated`, which the handler always fails on (membership activation relies on this endpoint); the `/dev/` stage is used by prod webhooks; subscribed events do not match handled events (`invoice.paid`, `customer.subscription.deleted` handled but not subscribed on donations endpoint); no event-ID de-duplication; the donations/programs handler decrypts live keys before verifying the signature; `customer.subscription.updated` handler always raises | Stripe `GetWebhookEndpoints`; `webhook/app.py:246-299, 455-457`; `stripe_webhook/app.py:101-182` | Membership/subscription state can drift from Stripe; duplicate receipts/stats on retries |
| ARC-8 | High | Observability gaps: no alarms, no API Gateway access logs, no tracing, no WAF, no throttling/usage plans; Lambda log groups never expire (3.9 GB) and log full events (`log_event=True`) containing JWTs, request bodies and PII | `cloudwatch describe-alarms` (0); `apigateway get-stage`; `logs describe-log-groups`; `user/app.py:283`, `payment_account/app.py:220` | Incidents go unnoticed; PII/secrets persist in logs; abuse of public endpoints is unthrottled |
| ARC-9 | Medium | Short timeouts for Stripe/KMS-calling functions: `WebhookFunction` 3 s, `SubscriptionFunction` 3 s, `MembershipFunction` 3 s, `PaymentAccounts` 3 s, `ScheduledDonation` 3 s, `PostAuthentication` (VPC + RDS on every login) 3 s | `lambda get-function-configuration`; `template.yaml:2109, 2425, 2540, 2863, 2931, 3177` | Timeouts cause Stripe webhook retries and login failures on cold start |
| ARC-10 | Medium | Synchronous Lambda→Lambda chains under a 30 s Lambda / 29 s API limit: approve application → up to 3 sequential Stripe calls via `StripeService` (20 s each) | `student_application_service/app.py:1849-1930`; `template.yaml:412-450` | API 504 with Stripe side effects already applied (no idempotency) |
| ARC-11 | Medium | Single API and single stage named `dev` serves prod; stray `Stage` stage; edge-optimized with `*` CORS and no GatewayResponses (401/403 responses lack CORS headers) | `apigateway get-stages`; `template.yaml:2032-2051, 3213` | Environment ambiguity; browser clients cannot read auth errors |
| ARC-12 | Medium | Prod, test and an unrelated HR system (out of scope [OWNER-CONFIRMED, 08 Q-20]) share one AWS account/region; `Environment`-prefixed fixed names prevent two stacks with the same environment | `resourcegroupstaggingapi get-resources`; `cfn list-stacks` | Blast radius and IAM scope are account-wide; cost and access cannot be separated |
| ARC-13 | Medium | Identity is split across Cognito, DynamoDB `prod-users`, and RDS `parent`/`teacher` joined only by email; no cross-store transaction; PostConfirmation/PostAuthentication swallow errors | `PostConfirmationTrigger/app.py:64-72`, `PostAuthenticationTrigger/app.py:21-30`, `parent.py:12` | Orphaned or missing rows; role changes write DynamoDB then Postgres with no compensation |
| ARC-14 | Medium | S3 content bucket: public-access block partially off, anonymous read on 3 prefixes, CORS `*`, no lifecycle on `temp/` upload prefixes, no versioning; financial-aid PII lives in the same bucket under `private/` and `ListBucket` is granted on the whole bucket | `s3api get-public-access-block/get-bucket-lifecycle-configuration/get-bucket-cors`; `template.yaml:973-981, 1955-1987` | Accidental exposure risk; orphan uploads accumulate |
| ARC-15 | Medium | Cognito prod pool: MFA off, open self sign-up, no groups; PreSignUp lists the entire user pool for every sign-up within a 3 s timeout (5 s Cognito limit) and is attached out of band | `cognito-idp describe-user-pool`; `PreSignUpTrigger/app.py:44-60` | Weak account protection; sign-up latency/failure as the pool grows; trigger lost on re-creation |
| ARC-16 | Medium | Private subnets have no NAT; VPC Lambdas cannot reach Stripe, Cognito, STS, Secrets Manager or CloudWatch Logs except through the 6 endpoints; the design forces Stripe calls into non-VPC Lambdas (`StripeService`, `BookFeeCheckout`) and a code comment claims `IdentityService` calls Cognito group APIs without an endpoint or IAM permission | `ec2 describe-nat-gateways` (none), `describe-vpc-endpoints`; `template.yaml:63-65, 843-873` | Extra hop, coupling, and latent failures for any future VPC→internet call |
| ARC-17 | Medium | Stripe keys in DynamoDB with per-field KMS ciphertext, no encryption context, decrypted per request without caching (KMS + DynamoDB calls on every request); unused Secrets Manager secret `StripeCredentials`; "test mode falls back to live key" in 5 functions | `payment_account/app.py:47-70`, `checkout/app.py:64`, `webhook/app.py:37-38`, `stripe_service/app.py:45-49` | Cost/latency, and a misconfigured test mode charges real cards |
| ARC-18 | Medium | Runtime/dependency hygiene: Node.js 20 (past upstream end-of-life) with a Python layer attached via Globals; stripe unpinned in 2 modules; mixed Python 3.12/3.13; `mypy_boto3_*` shipped at runtime | `template.yaml:59, 3086`; `product/requirements.txt`; `categories/app.py:12` | Upgrade risk; larger packages |
| ARC-19 | Low | Hard-coded config: SES identity ARN with account ID and region in the Cognito email config, org mailboxes and charity name/address/CRA number as literals, `cad` currency, S3 region, stage name `dev`, account name `schools` | `template.yaml:1437, 2124-2125, 3092-3102, 3035`; `product/app.py:73-75`; `book_fee_checkout/app.py:17` | Not portable; changes require redeploys |
| ARC-20 | Low | Scheduled jobs run at fixed UTC times with no alarm/idempotency; "today" is computed in UTC (01:00 UTC = evening in Halifax) | `events describe-rule`; `donation_scheduler/app.py:153` | Charges land the evening before the intended date; failures unnoticed |
| ARC-21 | Low | Interface endpoints (4 services × 2 AZs) and a dedicated VPC exist only for the school Lambdas; there are 6 endpoints and 6 security groups to maintain per environment | `ec2 describe-vpc-endpoints` | Recurring hourly baseline cost per environment (quantified in the cost doc) |

## 6. Open Questions

Q1–Q11 were resolved on 2026-11-12 by owner answers and read-only checks (08 Q-1, Q-2, Q-20, Q-21, Q-26; R-1 – R-6) and are reflected above. The membership-channel answer (Q-1) conflicts with Stripe evidence; see 08 "Conflicts with evidence" (C-1).

| # | Question | Why unknown |
|---|---|---|
| Q12 | Are Cognito PreSignUp validation-data/clientMetadata fields actually sent by the portal (code accepts three locations for the phone number)? | Front-end not in repo |

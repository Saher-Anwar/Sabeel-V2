# 02 – API Endpoints (prod, deployed)

Source of truth: the deployed REST API `prod-users-api` (`uvk15slksj`, stage `dev`) exported with `apigateway get-export --parameters extensions=integrations`, cross-checked against `template.yaml` events and handler code. 179 non-OPTIONS methods (OPTIONS/CORS preflight methods are omitted). All paths are served under `https://uvk15slksj.execute-api.us-east-1.amazonaws.com/dev`.
Handler lines are the function that implements the route (`path:LINE`); `SS/` = `school_system/`. Tests ignored. Labels: [CONFIRMED] route/auth from deployed API; handler behaviour from static code reading [INFERRED from code] unless marked; [OWNER-CONFIRMED] = owner answer in [08-answers.md](08-answers.md).
Callers: the Amplify portal is the only client of this API [OWNER-CONFIRMED, 08 Q-21]. `api-spec/openapi.yaml` matches the deployed API on 178 of 179 method+path pairs (bodies not compared); `refactored-api-spec/` is a redesign, not an as-is description [CONFIRMED, 08 R-9].

**Auth legend** (the gateway column is [CONFIRMED]; the in-code part is from code reading)

| Code | Meaning |
|---|---|
| Public | API Gateway authorizer = NONE (anyone on the internet) |
| Public+Sig | Public route; authenticated only by Stripe webhook signature |
| JWT | Cognito authorizer only (accepts the Cognito **ID token**: no scopes on any operation [CONFIRMED, 08 R-7]); **no role or ownership check in code** |
| JWT+A | JWT + in-code check that `Admin` is in `prod-users.role` (DynamoDB lookup by `claims.email`) |
| JWT+A* | JWT + role in {Admin, SchoolAdmin, Accounting, Teacher} (`SS/school_models_layer/school_models/api_helpers.py:29, 95-102`) |
| JWT+O | JWT + data scoped to the caller (claims email, or the caller's Postgres `Parent` row) |
| JWT+body-email | JWT, but the acting identity is an `email`/`user_email` taken from the request body or query (not from the token) |

R/W legend: `DDB <table>` = DynamoDB `prod-<table>`; `RDS <Model>` = Postgres table via SQLModel; `STRIPE:<acct>` = Stripe account (`account_name` chosen by the caller for legacy modules; `schools` is hard-coded for the school system); `λ X` = synchronous Lambda invoke of X; SES = email; no SNS is used anywhere.

## 1. Endpoint table


### Users, profile, roles (UsersFunction, py3.13)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| POST | `/v1/users` | `user/app.py:81` | JWT | Create a user profile (also created by PostConfirmation trigger) | required profile fields, `role`, optional base64 `profile_picture` (≤350 KB) | 201 item; 400; 409 email/phone in use | DDB users (get, phone-number-index query, put) |
| GET | `/v1/users/{email}` | `user/app.py:120` | JWT | Fetch any user by email | path email | 200 raw item; 404 | DDB users |
| GET | `/v1/users` | `user/app.py:134` | JWT | List all users (50-item scan pages) | `next_token` | 200 `{items,next_token}` | DDB users (scan) |
| PUT | `/v1/users/{email}` | `user/app.py:163` | JWT | Update profile incl. `role` | any `USER_FIELDS` incl. `role` | 200 `{message}`; 404; 409; 400 | DDB users (get, query phone idx, update) |
| POST | `/v1/users/{email}/sub-roles` | `user/app.py:209` | JWT | Append a sub-role | `{sub_role}` | 200 `{email,sub_role}` | DDB users (list_append) |
| DELETE | `/v1/users/{email}/sub-roles` | `user/app.py:233` | JWT | Remove a sub-role | `{sub_role}` (body on DELETE) | 200 | DDB users |
| PUT | `/v1/users/{email}/membership` | `user/app.py:258` | JWT | Set membership type/status/dependants | `membership_type`,`membership_status`,`dependants` | 200; 500 on missing user | DDB users |

Role administration in practice: only an Admin assigns roles, either through the API or by editing `prod-users` directly [OWNER-CONFIRMED, 08 Q-13]. The code does not enforce this: any signed-in user can write `role` here (API-2), and Teacher/Accounting/SchoolAdmin pass the check on `/v1/identity/roles` (API-5). Recorded as conflict C-2 in 08.

### Membership applications (MembershipApplicationsFunction)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| POST | `/v1/membership/application` | `membership_application/app.py:180` | JWT | Submit membership application | `email`,`membership_type`,`reference1/2`,`dependants` | 201; 400; 409 active app exists | DDB applications (query, put), users (get); stream → SES |
| GET | `/v1/membership/application` | `membership_application/app.py:233` | JWT | List one email's applications | query `email`,`next_token` | 200 `{items,next_token}`; 404 | DDB applications, users (name enrichment) |
| GET | `/v1/membership/applications` | `membership_application/app.py:267` | JWT | List all applications | `next_token` | 200 `{items,next_token}` | DDB applications (scan), users |
| PUT | `/v1/membership/application` | `membership_application/app.py:296` | JWT | Change application fields/status (status change triggers email) | `email`,`application_date`,`status`,… | 200; 400; 404 | DDB applications (update) → stream → SES |

### Membership product (MembershipFunction)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| PUT | `/v1/membership` | `membership/app.py:180` | JWT+A | Create/idempotently ensure the single membership product + Stripe price | `name`,`description`,`account_name`,`price_in_cents`,`currency`,`interval` | 201/200 item; 409 | DDB products (GSI type-index, put); STRIPE:account_name (Product, Price); KMS |
| GET | `/v1/membership` | `membership/app.py:305` | Public | Read the membership product | none | 200 item; 404 | DDB products (GSI) |
| PATCH | `/v1/membership` | `membership/app.py:321` | JWT+A | Update membership product (price change creates new Stripe Price) | `name`,`price_in_cents`,`interval`,`visibility`,`status`,`category` | 200 `{id,updated_fields}` | DDB products; STRIPE (Price, Product); KMS |
| DELETE | `/v1/membership` | `membership/app.py:440` | JWT+A | Archive membership product | none | 200; 404 | DDB products; STRIPE (Product active=false); KMS |

### Products (ProductFunction)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| GET | `/v1/products` | `product/app.py:270` | Public | List products (filters) | `product_type`,`account_name`,`category`,`next_token` | 200 `{items,next_token}` | DDB products (GSIs or scan) |
| GET | `/v1/products/{productId}` | `product/app.py:339` | Public | Get one product | path id | 200; 404 | DDB products |
| POST | `/v1/products/stripe` | `product/app.py:376` | JWT+A | Create Stripe-backed product (donation/other) | `name`,`account_name`,`price_in_cents`,`currency`,`mode`,`interval`,`partner_ids`,`category`,`banner_image_key` | 201 `{product_id,price_id,…}` | STRIPE:account_name (Product); DDB products, partners, categories (count); S3 (move banner); KMS |
| POST | `/v1/products/partner` | `product/app.py:476` | JWT+A | Create partner (external-link) product | `PartnerProduct` body | 201 | DDB products, partners, categories; S3 |
| PATCH | `/v1/products/{productId}` | `product/app.py:529` | JWT+A | Update product; price change creates new Stripe Price | `StripeProductUpdate`/`PartnerProductUpdate` | 200; 409 concurrent | DDB products, categories; STRIPE; S3 |
| DELETE | `/v1/products/{productId}` | `product/app.py:762` | JWT+A | Archive Stripe product / delete partner product | path id | 200 | DDB products, categories; STRIPE |
| POST | `/v1/products/banner/upload-url` | `product/app.py:867` | JWT+A | Presigned PUT for banner | `content_type` | 200 `{upload_url,banner_key,expires_in:300}` | S3 `temp/product-banners/` |

### Categories (CategoriesFunction)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| GET | `/v1/categories` | `categories/app.py:154` | Public | List categories | `next_token` | 200 `{items,next_token}` | DDB categories (scan) |
| GET | `/v1/categories/{categoryName}` | `categories/app.py:195` | Public | Get one category | path name | 200; 404 | DDB categories |
| POST | `/v1/categories` | `categories/app.py:220` | JWT+A | Create category with banner | `name`,`banner_image_key` | 201; 409 | DDB categories; S3 (copy+delete) |
| PATCH | `/v1/categories/{categoryName}` | `categories/app.py:276` | JWT+A | Update banner (**always fails**: bad expression placeholder `categories/app.py:306`); not called by the portal [OWNER-CONFIRMED, 08 Q-15] | `banner_image_key` | 500 in practice | DDB categories; S3 |
| DELETE | `/v1/categories/{categoryName}` | `categories/app.py:325` | JWT+A | Delete if `product_count`=0 | path name | 200; 404; 409 | DDB categories |
| POST | `/v1/categories/banner/upload-url` | `categories/app.py:388` | JWT+A | Presigned PUT for banner | `content_type` | 200 `{upload_url,banner_key,expires_in}` | S3 `temp/category-banners/` |

### Partners (PartnersFunction)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| GET | `/v1/partners` | `partners/app.py:207` | Public | List partners | `next_token` | 200 `{items,next_token}` | DDB partners (scan) |
| POST | `/v1/partners` | `partners/app.py:155` | JWT+A | Create partner | `name`,`website_url`,`logo_image_key` | 201 `{partner_id,…}` | DDB partners; S3 (copy+delete) |
| GET | `/v1/partners/{partnerId}` | `partners/app.py:248` | Public | Get one partner | path id | 200; 404 | DDB partners |
| PATCH | `/v1/partners/{partnerId}` | `partners/app.py:272` | JWT+A | Update partner | `name`,`website_url`,`logo_image_key` | 200; 404 | DDB partners; S3 |
| DELETE | `/v1/partners/{partnerId}` | `partners/app.py:320` | JWT+A | Delete partner (no reference check) | path id | 200; 404 | DDB partners |
| POST | `/v1/partners/logo/upload-url` | `partners/app.py:356` | JWT+A | Presigned PUT for logo | `content_type` | 200 `{upload_url,logo_key,expires_in}` | S3 `temp/partners-logos/` |

### Announcements (AnnouncementsFunction)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| POST | `/v1/announcements` | `announcement/app.py:40` | JWT | Create announcement | `title`,`body`,`audience`,`status`,`publish_date`,`expires_at` | 201 item; 400 | DDB announcements |
| GET | `/v1/announcements` | `announcement/app.py:58` | JWT | List active announcements (audience not enforced) | `next_token` | 200 `{items,next_token}` | DDB announcements (GSI status-publish_date-index) |
| GET | `/v1/announcements/all` | `announcement/app.py:93` | JWT | List all announcements | `next_token` | 200 `{items,next_token}` | DDB announcements (scan) |
| GET | `/v1/announcements/{id}` | `announcement/app.py:122` | JWT | Get one | path id | 200; 404 | DDB announcements |
| PATCH | `/v1/announcements/{id}` | `announcement/app.py:134` | JWT | Update announcement | partial body | 200 `{id,updated_fields}`; 404 | DDB announcements |
| DELETE | `/v1/announcements/{id}` | `announcement/app.py:168` | JWT | Delete announcement | path id | 200; 404 | DDB announcements |

### References (ReferencesFunction)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| GET | `/v1/reference` | `reference/app.py:44` | JWT | List references (reference persons) | `next_token` | 200 `{items,next_token}` | DDB references (scan) |
| POST | `/v1/reference` | `reference/app.py:83` | JWT | Create reference | `first_name`,`last_name`,`title`,`profile_picture` | 201; 400 | DDB references |
| PUT | `/v1/reference/{referenceId}` | `reference/app.py:111` | JWT | Update reference | same fields | 200; 404 | DDB references |
| DELETE | `/v1/reference/{referenceId}` | `reference/app.py:152` | JWT | Delete reference | path id | 200 `{status}`; 404 | DDB references |

### Polls (PollsFunction; raw handler, no claims read)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| GET | `/v1/polls` | `poll/app.py:47` | JWT+body-email | List polls by status with caller's vote | `status`(req),`poll_type`,`user_email`,`limit`,`next_token` | 200 `{polls,next_token}`; 400 | DDB polls (GSI), votes |
| POST | `/v1/poll` | `poll/app.py:132` | JWT | Create poll (draft) | `title`,`poll_type`,`options[]`,`start_date`,`end_date`,`anonymous_voting` | 201 | DDB polls |
| GET | `/v1/poll/{pollId}` | `poll/app.py:178` | JWT+body-email | Get poll with vote counts | `user_email` | 200; 404 | DDB polls, votes |
| PUT | `/v1/poll/{pollId}` | `poll/app.py:230` | JWT | Update poll / change status | title,description,options,status… | 200 | DDB polls |
| DELETE | `/v1/poll/{pollId}` | `poll/app.py:304` | JWT | Delete poll (votes orphaned) | path id | 200 | DDB polls |
| POST | `/v1/poll/{pollId}/vote` | `poll/app.py:319` | JWT+body-email | Cast a vote (member types only for member polls) | `user_email`,`selected_option` | 201 `{status,vote_id}`; 403; 404; 409 | DDB votes (conditional put), polls (update), users (get) |
| GET | `/v1/user/{userEmail}/votes` | `poll/app.py:395` | JWT+body-email | List a user's votes | `limit`,`next_token` | 200 `{votes,next_token}` | DDB votes (GSI user_email-index) |

### Ramadan config (RamadanConfigFunction)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| POST | `/v1/admin/ramadan-config` | `ramadan_config/app.py:50` | JWT+A | Create Ramadan period | `year`,`start_date`,`end_date`,`enabled` | 200 item; 400 | DDB ramadan-config |
| PUT | `/v1/admin/ramadan-config/{year}` | `ramadan_config/app.py:86` | JWT+A | Update period | partial | 200; 404 | DDB ramadan-config |
| DELETE | `/v1/admin/ramadan-config/{year}` | `ramadan_config/app.py:130` | JWT+A | Delete period | path year | 200 | DDB ramadan-config |
| GET | `/v1/ramadan-config/{year}` | `ramadan_config/app.py:148` | Public | Read period | path year | 200; 404 | DDB ramadan-config |

### Checkout (CheckoutFunction; no in-code auth on any route)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| POST | `/v1/checkout/session` | `checkout/app.py:103` | Public | Create embedded Stripe Checkout Session | `email`,`product{…}`,`custom_price`,`quantity`,`return_url` | 201 `{client_secret}`; 400; 404 | DDB payment-accounts, customer-accounts; KMS; STRIPE:account_name (Customer, Checkout Session) |
| GET | `/v1/checkout/session-status` | `checkout/app.py:178` | JWT | Poll Checkout Session status | `session_id`,`account_name` | 200 `{status,customer_email}` | KMS; STRIPE (Session retrieve) |
| POST | `/v1/checkout/setup` | `checkout/app.py:206` | Public | Create SetupIntent to save a card (**always raises**: 3-arg call to 2-arg helper `checkout/app.py:224`); not called by the portal [OWNER-CONFIRMED, 08 Q-15] | `account_name`,`email` | 500 in practice (intended 200 `{clientSecret}`) | DDB users, customer-accounts; STRIPE (Customer, SetupIntent) |
| GET | `/v1/checkout/payment-methods` | `checkout/app.py:240` | JWT+body-email | List saved cards (brand,last4,expiry) | `account_name`,`email` | 200 `{payment_methods[]}` | DDB customer-accounts; STRIPE (PaymentMethod list) |
| POST | `/v1/checkout/portal` | `checkout/app.py:283` | JWT+body-email | Create Stripe billing-portal link | `account_name`,`email`,`return_url` | 200 `{url}`; 404 | DDB customer-accounts; STRIPE (billing_portal Session) |

### Customer ↔ Stripe customer mapping (CustomerAccountsFunction)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| POST | `/v1/customer-stripe-account` | `customer_accounts/app.py:30` | JWT+body-email | Register email → Stripe customer id | `email`,`accountName`,`customerId`,`previousCustomerIds` | 201; 400; 409 | DDB customer-accounts |
| GET | `/v1/customer-stripe-account` | `customer_accounts/app.py:68` | JWT+body-email | Get one mapping | `email`,`accountName` | 200; 404 | DDB customer-accounts |
| PUT | `/v1/customer-stripe-account` | `customer_accounts/app.py:104` | JWT+body-email | Change customer id (old id pushed to history) | `email`,`accountName`,`customerId` | 200; 404; 500 if both customerId and previousCustomerIds | DDB customer-accounts |
| DELETE | `/v1/customer-stripe-account` | `customer_accounts/app.py:162` | JWT+body-email | Delete mapping | `email`,`accountName` | 200; 404 | DDB customer-accounts |
| GET | `/v1/customer-stripe-accounts` | `customer_accounts/app.py:89` | JWT+body-email | List all mappings for an email | `email` | 200 array | DDB customer-accounts |

### Payment (Stripe key) accounts (PaymentAccountsFunction)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| GET | `/v1/payment-accounts` | `payment_account/app.py:94` | Public | List all payment accounts **with decrypted secret/webhook keys** | none | 200 array incl. plaintext keys | DDB payment-accounts (scan); KMS (decrypt ×5 per item) |
| GET | `/v1/payment-account/{accountName}` | `payment_account/app.py:102` | Public | Get one account **with decrypted secret/webhook keys**; the portal does not use it, only `/public-key` [OWNER-CONFIRMED, 08 Q-14] | path name | 200 item incl. plaintext keys; 404 | DDB payment-accounts; KMS |
| GET | `/v1/payment-account/{accountName}/public-key` | `payment_account/app.py:115` | Public | Get publishable key (live/test by `USE_TEST_MODE`) | path name | 200 `{account_name,publishable_key}` | DDB payment-accounts; KMS |
| POST | `/v1/payment-account` | `payment_account/app.py:144` | JWT+A | Create account (keys stored KMS-encrypted) | `account_name`,`secret_live_key`,`public_live_key`,`secret_test_key`,`public_test_key`,`webhook_secret` | 201; 400; 409 | DDB payment-accounts; KMS (encrypt) |
| PUT | `/v1/payment-account/{accountName}` | `payment_account/app.py:174` | JWT+A | Replace key fields | any key field | 200; 404 | DDB payment-accounts; KMS |
| DELETE | `/v1/payment-account/{accountName}` | `payment_account/app.py:205` | JWT+A | Delete account | path name | 200; 404 | DDB payment-accounts |

### Subscriptions (SubscriptionFunction)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| DELETE | `/v1/subscription` | `subscription/app.py:88` | JWT+body-email | Request cancellation of a membership subscription | `email`,`account_name`,`reason` (body on DELETE) | 200 `{message,request_date}`; 404; 409 | DDB customer-accounts, cancellation-requests; STRIPE (Subscription list) |
| GET | `/v1/subscription/cancellations` | `subscription/app.py:164` | JWT+A | List cancellation requests | `status`,`next_token` | 200 `{items,next_token}` | DDB cancellation-requests (GSI/scan) |
| PUT | `/v1/subscription/cancellation` | `subscription/app.py:208` | JWT+A | Approve/reject cancellation | `email`,`request_date`,`action` | 200; 400; 404 | DDB cancellation-requests, users; STRIPE (Subscription cancel) |
| GET | `/v1/subscriptions` | `subscription/app.py:285` | JWT+O | List caller's subscriptions | `status`,`next_token` | 200 `{items,next_token}` | DDB subscriptions (GSI email-status-index) |
| DELETE | `/v1/subscriptions/{subscriptionId}` | `subscription/app.py:326` | JWT+O | Cancel own subscription immediately | path id | 200; 403; 404; 409 | DDB subscriptions; STRIPE (cancel) |
| PATCH | `/v1/subscriptions/{subscriptionId}` | `subscription/app.py:382` | JWT+O | Change own subscription amount (any positive value) | `{amount}` | 200 | DDB subscriptions; STRIPE (Price create, Subscription modify) |
| PUT | `/v1/subscriptions/{subscriptionId}/resume` | `subscription/app.py:465` | JWT+O | Un-cancel (cancel_at_period_end=false) | path id | 200 | DDB subscriptions; STRIPE |

### Scheduled donations (ScheduledDonationFunction)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| POST | `/v1/donations/schedules` | `scheduled_donation/app.py:73` | JWT+O | Schedule off-session donations on given dates | `account_name`,`amount_cents`,`payment_method_id`,`donations[]` (dates) | 200 item; 400; 404 | DDB donation-schedules, payment-accounts, customer-accounts; KMS; STRIPE (PaymentMethod retrieve) |
| GET | `/v1/donations/schedules` | `scheduled_donation/app.py:139` | JWT+O | List caller's schedules | none | 200 `{schedules[]}` | DDB donation-schedules (GSI email-created_at-index) |
| DELETE | `/v1/donations/schedules/{scheduleId}` | `scheduled_donation/app.py:150` | JWT+O | Cancel pending dates of own schedule | path id | 200 | DDB donation-schedules |

### Tax receipts (TaxReceiptFunction, Node 20)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| POST | `/v1/tax-receipt/aggregate` | `tax_receipt/app.ts:340` | JWT+O | Generate yearly aggregate PDF and email it | `{year}` | 200 `{receipt_number,total_amount_cad,donation_count,year}`; 404 | DDB tax-receipts; SES (SendRawEmail) |
| GET | `/v1/tax-receipts` | `tax_receipt/app.ts:440` | JWT+O | List caller's receipts | `year` | 200 `{receipts[]}` | DDB tax-receipts (GSI email-issued_at-index) |

### Stripe webhook – donations / programs (WebhookFunction)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| POST | `/v1/webhook/{accountName}` | `webhook/app.py:246` | Public+Sig | Receive Stripe events for account `donations`/`programs`; verify signature | Stripe event JSON | 200 `{received:true}`; 400; 404; 500 | DDB payment-accounts, users, applications, subscriptions, products; KMS; STRIPE (Customer/Product retrieve); λ TaxReceipt (async) |

### School – identity (IdentityServiceFunction)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| POST | `/v1/students` | `SS/identity_service/app.py:224` | JWT+O | Create a student linked to caller | `first_name`,`last_name`,`relationship_type`,`date_of_birth`,`gender`,`medical_notes`,… | 201; 400 | RDS Student, StudentParent |
| GET | `/v1/admin/students` | `SS/identity_service/app.py:274` | JWT+A* | List students (filter enrollment_status) | `limit`,`offset`,`enrollment_status` | 200 paginated | RDS Student, Enrollment |
| GET | `/v1/students` | `SS/identity_service/app.py:331` | JWT+O | List caller's students | none | 200 `{items}` | RDS Student, StudentParent, Parent |
| GET | `/v1/students/{student_id}` | `SS/identity_service/app.py:351` | JWT+O | Get own student | path id | 200; 404 | RDS |
| PATCH | `/v1/students/{student_id}` | `SS/identity_service/app.py:369` | JWT+O | Update own student | StudentUpdate | 200; 400 | RDS Student |
| DELETE | `/v1/students/{student_id}` | `SS/identity_service/app.py:416` | JWT+O | Delete own student (any status) | path id | 200 | RDS Student |
| GET | `/v1/identity/parents/me` | `SS/identity_service/app.py:443` | JWT+O | Own parent profile | none | 200 | RDS Parent |
| PATCH | `/v1/identity/parents/me` | `SS/identity_service/app.py:458` | JWT+O | Update spouse contact | `spouse_email`,`spouse_name`,`spouse_phone_number` | 200 | RDS Parent |
| GET | `/v1/admin/parents` | `SS/identity_service/app.py:502` | JWT+A* | List parents | `limit`,`offset` | 200 paginated | RDS Parent |
| POST | `/v1/identity/roles` | `SS/identity_service/app.py:533` | JWT+A* | Add role to a user (Teacher also creates Teacher row) | `email`,`role` | 200; 400; 404 | DDB users (list_append); RDS Teacher |
| DELETE | `/v1/identity/roles` | `SS/identity_service/app.py:592` | JWT+A* | Remove role (Teacher → inactive) | `email`,`role` | 200 | DDB users; RDS Teacher |

### School – programs, terms, schedules, classrooms (ClassroomEnrollmentServiceFunction)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| POST | `/v1/admin/stripe/products` | `SS/classroom_enrollment_service/app.py:722` | JWT+A* | Create one Stripe Product per program type (idempotent via settings) | none | 200 `{type:product_id}` | RDS SchoolSystemSettings; λ StripeService |
| POST | `/v1/admin/programs` | `SS/classroom_enrollment_service/app.py:781` | JWT+A* | Create program + Stripe monthly Price | `type`,`weekend_days`,`price_in_cents`,`book_fee_in_cents`,`max_classes`,`start_year`,`end_year` | 201; 400 | RDS Program, SchoolSystemSettings; λ StripeService (STRIPE:schools) |
| GET | `/v1/programs` | `SS/classroom_enrollment_service/app.py:849` | JWT | List programs (no role check) | `limit`,`offset` | 200 paginated | RDS Program |
| GET | `/v1/admin/programs/{program_id}` | `SS/classroom_enrollment_service/app.py:872` | JWT+A* | Get program | path id | 200; 404 | RDS Program |
| PATCH | `/v1/admin/programs/{program_id}` | `SS/classroom_enrollment_service/app.py:886` | JWT+A* | Update program (price change not pushed to Stripe) | ProgramUpdate | 200; 400 | RDS Program |
| DELETE | `/v1/admin/programs/{program_id}` | `SS/classroom_enrollment_service/app.py:932` | JWT+A* | Delete program | path id | 200 | RDS Program |
| POST | `/v1/admin/academic-terms` | `SS/classroom_enrollment_service/app.py:962` | JWT+A* | Create term | `program_id`,`term_type`,`name`,`start_date`,`end_date` | 201 | RDS AcademicTerm |
| GET | `/v1/admin/academic-terms` | `SS/classroom_enrollment_service/app.py:991` | JWT+A* | List terms | paging | 200 paginated | RDS AcademicTerm |
| GET | `/v1/admin/academic-terms/{term_id}` | `SS/classroom_enrollment_service/app.py:1015` | JWT+A* | Get term | path id | 200; 404 | RDS AcademicTerm |
| PATCH | `/v1/admin/academic-terms/{term_id}` | `SS/classroom_enrollment_service/app.py:1031` | JWT+A* | Update term | AcademicTermUpdate | 200 | RDS AcademicTerm |
| DELETE | `/v1/admin/academic-terms/{term_id}` | `SS/classroom_enrollment_service/app.py:1072` | JWT+A* | Delete term | path id | 200 | RDS AcademicTerm |
| POST | `/v1/admin/schedules` | `SS/classroom_enrollment_service/app.py:1104` | JWT+A* | Create class schedule | `start_time`,`end_time`,`days_of_week` | 201 | RDS Schedule |
| GET | `/v1/admin/schedules` | `SS/classroom_enrollment_service/app.py:1133` | JWT+A* | List schedules | paging | 200 paginated | RDS Schedule |
| GET | `/v1/admin/schedules/{schedule_id}` | `SS/classroom_enrollment_service/app.py:1157` | JWT+A* | Get schedule | path id | 200; 404 | RDS Schedule |
| PATCH | `/v1/admin/schedules/{schedule_id}` | `SS/classroom_enrollment_service/app.py:1173` | JWT+A* | Update schedule | ScheduleUpdate | 200 | RDS Schedule |
| DELETE | `/v1/admin/schedules/{schedule_id}` | `SS/classroom_enrollment_service/app.py:1214` | JWT+A* | Delete schedule | path id | 200 | RDS Schedule |
| POST | `/v1/admin/classrooms` | `SS/classroom_enrollment_service/app.py:1246` | JWT+A* | Create classroom; recompute teacher-parent discounts | `program_id`,`name`,`capacity`,`schedule_id`,`teacher_id`,`min_age`,`max_age` | 201 | RDS Classroom, StudentApplication, Subscription; SQS PlacementQueue; λ StripeService |
| GET | `/v1/admin/classrooms` | `SS/classroom_enrollment_service/app.py:1298` | JWT+A* | List classrooms | paging | 200 paginated | RDS Classroom |
| GET | `/v1/admin/teachers` | `SS/classroom_enrollment_service/app.py:1324` | JWT+A* | List teachers | `is_active`,paging | 200 paginated | RDS Teacher |
| GET | `/v1/admin/classrooms/{classroom_id}` | `SS/classroom_enrollment_service/app.py:1368` | JWT+A* | Get classroom | path id | 200; 404 | RDS Classroom |
| PATCH | `/v1/admin/classrooms/{classroom_id}` | `SS/classroom_enrollment_service/app.py:1384` | JWT+A* | Update classroom; recompute discounts; re-queue placement | ClassroomUpdate | 200; 400 | RDS Classroom, …; SQS; λ StripeService |
| DELETE | `/v1/admin/classrooms/{classroom_id}` | `SS/classroom_enrollment_service/app.py:1464` | JWT+A* | Delete classroom | path id | 200 | RDS Classroom |
| POST | `/v1/admin/enrollments` | `SS/classroom_enrollment_service/app.py:1496` | JWT+A* | Manually enroll a student (PENDING_CONFIRMATION) | `student_id`,`classroom_id`,`enrolled_at`,`override_age_range` | 201; 400 | RDS Enrollment, WaitlistEntry |
| GET | `/v1/admin/enrollments` | `SS/classroom_enrollment_service/app.py:1593` | JWT+A* | List enrollments | `classroom_id`,`student_id`,paging | 200 paginated | RDS Enrollment |
| GET | `/v1/admin/enrollments/{enrollment_id}` | `SS/classroom_enrollment_service/app.py:1632` | JWT+A* | Get enrollment | path id | 200; 404 | RDS Enrollment |
| PATCH | `/v1/admin/enrollments/{enrollment_id}` | `SS/classroom_enrollment_service/app.py:1648` | JWT+A* | Update/move enrollment | EnrollmentUpdate | 200; 400 | RDS Enrollment; SQS |
| DELETE | `/v1/admin/enrollments/{enrollment_id}` | `SS/classroom_enrollment_service/app.py:1737` | JWT+A* | Delete enrollment (no Stripe cancel) | path id | 200 | RDS Enrollment |
| POST | `/v1/admin/enrollments/{enrollment_id}/move` | `SS/classroom_enrollment_service/app.py:1764` | JWT+A* | Move student within program | `classroom_id`,`override_age_range` | 200; 400 | RDS Enrollment; SQS |
| GET | `/v1/admin/waitlist` | `SS/classroom_enrollment_service/app.py:1849` | JWT+A* | List waitlist entries | `program_id`,`status`,paging | 200 paginated | RDS WaitlistEntry |
| GET | `/v1/admin/waitlist/{waitlist_entry_id}` | `SS/classroom_enrollment_service/app.py:1896` | JWT+A* | Get waitlist entry | path id | 200; 404 | RDS WaitlistEntry |
| POST | `/v1/admin/waitlist/{waitlist_entry_id}/place` | `SS/classroom_enrollment_service/app.py:1912` | JWT+A* | Place entry into a classroom | `classroom_id`,`override_age_range` | 201 | RDS Enrollment, WaitlistEntry; SQS |
| POST | `/v1/admin/waitlist/{waitlist_entry_id}/cancel` | `SS/classroom_enrollment_service/app.py:2009` | JWT+A* | Cancel entry | none | 200 | RDS WaitlistEntry |
| POST | `/v1/admin/waitlist/{waitlist_entry_id}/reset` | `SS/classroom_enrollment_service/app.py:2048` | JWT+A* | Delete enrollment, set entry back to WAITING | none | 200 | RDS Enrollment, WaitlistEntry; SQS |
| POST | `/v1/admin/conducted-classes` | `SS/classroom_enrollment_service/app.py:2127` | JWT+A* | Record a class session | `classroom_id`,`class_date`,`lesson_summary`,`homework_s3_url` | 201 | RDS ConductedClasses |
| GET | `/v1/admin/conducted-classes` | `SS/classroom_enrollment_service/app.py:2175` | JWT+A* | List sessions | `classroom_id`,paging | 200 paginated | RDS ConductedClasses |
| GET | `/v1/admin/conducted-classes/{conducted_class_id}` | `SS/classroom_enrollment_service/app.py:2214` | JWT+A* | Get session | path id | 200; 404 | RDS ConductedClasses |
| PATCH | `/v1/admin/conducted-classes/{conducted_class_id}` | `SS/classroom_enrollment_service/app.py:2234` | JWT+A* | Update session | ConductedClassUpdate | 200 | RDS ConductedClasses |
| DELETE | `/v1/admin/conducted-classes/{conducted_class_id}` | `SS/classroom_enrollment_service/app.py:2288` | JWT+A* | Delete session | path id | 200 | RDS ConductedClasses |
| PUT | `/v1/admin/conducted-classes/{conducted_class_id}/attendance` | `SS/classroom_enrollment_service/app.py:2319` | JWT+A* | Upsert attendance | `entries[]{student_id,status,notes}` | 200 `{items}`; 400 | RDS Attendance, Enrollment |
| GET | `/v1/admin/conducted-classes/{conducted_class_id}/attendance` | `SS/classroom_enrollment_service/app.py:2409` | JWT+A* | List attendance | none | 200 `{items}` | RDS Attendance |
| GET | `/v1/my-children/attendance` | `SS/classroom_enrollment_service/app.py:2445` | JWT+O | Parent view of children's attendance | none | 200 `{items}` | RDS Attendance, ConductedClasses, StudentParent |

### School – applications (StudentApplicationServiceFunction)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| POST | `/v1/student_applications` | `SS/student_application_service/app.py:738` | JWT+O | Create application (optionally sibling application) | `student_id`,`program_id`,`application_type`,`assessment_taker_teacher_id`,`financial_aid_application_id`,`register_both_days` | 201; 409 | RDS StudentApplication, FinancialAidApplication, Program |
| GET | `/v1/student_applications` | `SS/student_application_service/app.py:916` | JWT+O | List own applications | `status` | 200 `{items}` | RDS StudentApplication |
| GET | `/v1/student_applications/{application_id}` | `SS/student_application_service/app.py:946` | JWT+O | Get own application | path id | 200; 404 | RDS |
| PATCH | `/v1/student_applications/{application_id}` | `SS/student_application_service/app.py:961` | JWT+O | Update; recompute discount and push to Stripe if approved | `application_type`,`consented`,`photo_consented`,`notes` | 200; 400 | RDS StudentApplication, Subscription; λ StripeService |
| DELETE | `/v1/student_applications/{application_id}` | `SS/student_application_service/app.py:1033` | JWT+O | Delete at any status | path id | 200 | RDS StudentApplication |
| POST | `/v1/student_applications/{application_id}/withdraw` | `SS/student_application_service/app.py:1059` | JWT+O | Withdraw submitted application | none | 200; 400 | RDS StudentApplication, Enrollment |
| POST | `/v1/student_applications/{application_id}/payment-method/setup-intent` | `SS/student_application_service/app.py:1324` | JWT+O | Get SetupIntent client secret | none | 200 `{setup_intent_client_secret}` | RDS Parent; λ StripeService (STRIPE:schools) |
| POST | `/v1/student_applications/{application_id}/payment-method` | `SS/student_application_service/app.py:1359` | JWT+O | Validate and attach payment method (≥90 days validity) | `payment_method_id` | 200; 400 | RDS StudentApplication; λ StripeService |
| POST | `/v1/student_applications/{application_id}/submit` | `SS/student_application_service/app.py:1414` | JWT+O | CREATED → SUBMITTED; waitlist entry; notify | none | 200; 400 | RDS StudentApplication, WaitlistEntry; SQS; SES |
| POST | `/v1/student_applications/{application_id}/reject` | `SS/student_application_service/app.py:1550` | JWT+A* | Reject application | `passed_assessment`,`notes` | 200 | RDS StudentApplication, Enrollment; SQS; SES |
| POST | `/v1/student_applications/{application_id}/approve` | `SS/student_application_service/app.py:1669` | JWT+A* | Approve: activate enrollment, create book fee, charge it, create/defer subscription | `notes` | 200; 400 | RDS StudentApplication, Enrollment, BookFee, PendingSubscription; λ StripeService (charge, subscription); SES |
| POST | `/v1/admin/student_applications/{application_id}/exempt-book-fee` | `SS/student_application_service/app.py:1185` | JWT+A* | Exempt from book fee | none | 200; 400 | RDS StudentApplication |
| POST | `/v1/admin/student_applications/{application_id}/teacher-assessment` | `SS/student_application_service/app.py:1137` | JWT+A* | Record assessment | `complete`,`notes` | 200 | RDS StudentApplication |
| GET | `/v1/admin/student_applications` | `SS/student_application_service/app.py:1239` | JWT+A* | List all applications | `status`,`passed_assessment`,paging | 200 paginated | RDS StudentApplication |
| GET | `/v1/admin/pending-subscriptions` | `SS/student_application_service/app.py:1294` | JWT+A* | List deferred subscriptions | paging | 200 paginated | RDS PendingSubscription |
| POST | `/v1/admin/student_applications/{application_id}/financial-aid` | **no handler found** | JWT (deployed only) | DRIFT: method exists in API Gateway, not in template or code | unknown | unknown (likely 404 from Lambda router) | unknown |

### School – financial aid, book fees, cancellations (FinancialServiceFunction)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| POST | `/v1/financial_aid_applications` | `SS/financial_service/app.py:596` | JWT+O | Create aid application | `notes` (ignored) | 201 | RDS FinancialAidApplication |
| GET | `/v1/financial_aid_applications` | `SS/financial_service/app.py:630` | JWT+O | List own aid applications | `status` | 200 `{items}` | RDS |
| GET | `/v1/financial_aid_applications/{financial_aid_application_id}` | `SS/financial_service/app.py:658` | JWT+O | Get own aid application | path id | 200; 404 | RDS |
| PATCH | `/v1/financial_aid_applications/{financial_aid_application_id}` | `SS/financial_service/app.py:671` | JWT+O | Update notes while SUBMITTED (`notes` not a model field) | `notes` | 200; 400 | RDS |
| DELETE | `/v1/financial_aid_applications/{financial_aid_application_id}` | `SS/financial_service/app.py:715` | JWT+O | Delete while SUBMITTED | path id | 200 | RDS |
| POST | `/v1/financial_aid_applications/{financial_aid_application_id}/documents/upload-url` | `SS/financial_service/app.py:751` | JWT+O | Presigned PUT for supporting document | `content_type`,`filename` | 200 `{upload_url,key,expires_in}` | S3 `private/users/<email>/financial_docs/`; RDS (s3_folder_url) |
| GET | `/v1/financial_aid_applications/{financial_aid_application_id}/documents` | `SS/financial_service/app.py:821` | JWT+O | List own documents | none | 200 `{items}` | S3 (list) |
| GET | `/v1/financial_aid_applications/{financial_aid_application_id}/documents/download-url` | `SS/financial_service/app.py:838` | JWT+O | Presigned GET | `key` | 200 `{download_url,expires_in}` | S3 |
| GET | `/v1/admin/financial_aid_applications` | `SS/financial_service/app.py:864` | JWT+A* | List all aid applications | `status`,paging | 200 paginated | RDS |
| GET | `/v1/admin/financial_aid_applications/{financial_aid_application_id}` | `SS/financial_service/app.py:891` | JWT+A* | Get any aid application | path id | 200 | RDS |
| GET | `/v1/admin/financial_aid_applications/{financial_aid_application_id}/documents` | `SS/financial_service/app.py:909` | JWT+A* | List applicant's documents | none | 200 | RDS Parent; S3 |
| GET | `/v1/admin/financial_aid_applications/{financial_aid_application_id}/documents/download-url` | `SS/financial_service/app.py:934` | JWT+A* | Presigned GET for applicant doc | `key` | 200 | S3 |
| POST | `/v1/admin/financial_aid_applications/{financial_aid_application_id}/approve` | `SS/financial_service/app.py:962` | JWT+A* | Approve with discount; recompute linked applications (the `financial_service` copy of the teacher/sibling/aid discount rules is the authoritative one of the three [OWNER-CONFIRMED, 08 Q-11]) | `discount_percent_granted` (no range check) | 200; 400 | RDS FinancialAidApplication, StudentApplication, Subscription; λ StripeService; SES |
| POST | `/v1/admin/financial_aid_applications/{financial_aid_application_id}/deny` | `SS/financial_service/app.py:1036` | JWT+A* | Deny aid application | none | 200 | RDS …; λ StripeService |
| GET | `/v1/admin/payment-statuses` | `SS/financial_service/app.py:1080` | JWT+A* | List subscriptions joined to student/classroom | paging | 200 paginated | RDS Subscription, Enrollment, Student, Classroom |
| GET | `/v1/book-fees` | `SS/financial_service/app.py:1133` | JWT+O | List own children's book fees | none | 200 `{items}` | RDS BookFee |
| POST | `/v1/book-fees/{book_fee_id}/checkout` | `SS/financial_service/app.py:1156` | JWT+O | Get Stripe Checkout URL for pending book fee | `return_url` (unvalidated) | 200 `{checkout_url}`; 400; 404 | RDS BookFee; λ BookFeeCheckout (STRIPE:schools) |
| GET | `/v1/admin/book-fees` | `SS/financial_service/app.py:1253` | JWT+A* | List book fees | filters,paging | 200 paginated | RDS BookFee |
| POST | `/v1/admin/book-fees/{book_fee_id}/mark-paid` | `SS/financial_service/app.py:1295` | JWT+A* | Manually mark PAID | none | 200 | RDS BookFee |
| POST | `/v1/admin/book-fees/{book_fee_id}/mark-exempt` | `SS/financial_service/app.py:1329` | JWT+A* | Mark EXEMPT | none | 200 | RDS BookFee, StudentApplication |
| POST | `/v1/cancellation-requests` | `SS/financial_service/app.py:1381` | JWT+O | Parent requests enrollment cancellation | `enrollment_id`,`reason` | 201; 400 | RDS CancellationRequest, Enrollment |
| GET | `/v1/cancellation-requests` | `SS/financial_service/app.py:1469` | JWT+O | List own requests | none | 200 `{items}` | RDS CancellationRequest |
| GET | `/v1/admin/cancellation-requests` | `SS/financial_service/app.py:1491` | JWT+A* | List all requests (unpaginated) | `status` | 200 `{items}` | RDS CancellationRequest |
| POST | `/v1/admin/cancellation-requests/{cancellation_request_id}/approve` | `SS/financial_service/app.py:1589` | JWT+A* | Approve: cancel Stripe subscription, drop enrollment | none | 200 | RDS Subscription, PendingSubscription, Enrollment, StudentApplication, CancellationRequest; λ StripeService; SES |
| POST | `/v1/admin/cancellation-requests/{cancellation_request_id}/deny` | `SS/financial_service/app.py:1817` | JWT+A* | Deny (terminated at term end by scanner) | none | 200 | RDS CancellationRequest |
| POST | `/v1/admin/enrollments/{enrollment_id}/cancel-subscription` | `SS/financial_service/app.py:1671` | JWT+A* | Admin-direct cancellation | none | 200 | RDS …; λ StripeService; SES |

### School – Stripe webhook (StripeWebhookFunction)

| Method | Path | Handler (file:line) | Auth | Purpose (1 line) | Request (key fields) | Response | Reads/Writes |
|---|---|---|---|---|---|---|---|
| POST | `/v1/webhook/school` | `SS/stripe_webhook/app.py:377` | Public+Sig | Receive `stripe-schools` events; verify signature | Stripe event JSON | 200 `{received,handled}`; 400; 500 (Stripe retries) | DDB payment-accounts; KMS; RDS Subscription, BookFee |

## 2. Non-HTTP entry points (part of the API surface)

| Entry point | Caller / trigger | Payload | Handler | Auth | Evidence |
|---|---|---|---|---|---|
| `TaxReceiptFunction` direct invoke `operation=send_individual` | `WebhookFunction`, `DonationSchedulerFunction` (async Event invoke) | `email`, `donor_name`, `donor_address`, `amount_cents`, `currency`, `payment_date`, `description`, `payment_intent_id`, `account_name` | `tax_receipt/app.ts:274, 477` | IAM only | `webhook/app.py:55-67`, `donation_scheduler/app.py:89-99` |
| `StripeServiceFunction` | school API Lambdas, scanner (sync invoke) | `{action, payload}` with actions `create_product`, `create_price_for_product`, `create_setup_intent`, `validate_and_attach_payment_method`, `create_subscription`, `update_subscription_discount`, `cancel_subscription`, `charge_book_fee`; returns `{error}` dicts instead of raising | `SS/stripe_service/app.py:321-339` | IAM only | `template.yaml:412-450, 704-749, 942-1000, 1344-1380` |
| `BookFeeCheckoutFunction` | `FinancialServiceFunction` (sync invoke) | `{book_fee_id, email, amount_in_cents, return_url}` → `{checkout_url, stripe_checkout_session_id}` | `SS/book_fee_checkout/app.py:69` | IAM only | `SS/financial_service/app.py:1198` |
| `MigrateFunction` | operator (manual invoke) | `{action: upgrade\|downgrade, target}` | `SS/db_migrations/app.py:6` | IAM only; `downgrade base` has no guard | `SS/db_migrations/app.py:16-26` |
| `MembershipApplicationsFunction` stream branch | DynamoDB Stream of `prod-membership-applications` | stream records (INSERT/MODIFY) | `membership_application/app.py:334-341` (dispatch), `:147-177` | IAM (event source mapping) | `lambda get-event-source-mapping` |
| `PlacementProcessorFunction` | SQS `PlacementQueue` | `{"program_id": uuid}` | `SS/placement_processor/app.py:164` | IAM | `template.yaml:398-405` |
| Scheduled: `DonationSchedulerFunction`, `SubscriptionScannerFunction`, `PollSchedulerFunction` | EventBridge `cron(0 1/7/10 * * ? *)` (UTC) | empty | `donation_scheduler/app.py:260`, `SS/subscription_scanner/app.py:128`, `poll/scheduler.py:10` | n/a | `events describe-rule` |
| Cognito triggers | Cognito | trigger events | `PreSignUpTrigger/app.py:63`, `PostConfirmationTrigger/app.py:9`, `PostAuthenticationTrigger/app.py:10` | n/a | `cognito-idp describe-user-pool` |

## 3. Code vs deployed

### 3.1 Summary

| Auth class (deployed gateway) | Methods | Notes |
|---|---|---|
| Public (authorizer NONE) | 15 | 2 Stripe webhooks, 8 catalog/config reads, 3 payment-account reads, 2 checkout POSTs [CONFIRMED] |
| Cognito JWT (default) | 164 | Of these, in-code role/owner checks vary (see Auth column) |
| Total non-OPTIONS | 179 | Template: 182 events − 2 explicit OPTIONS − 2 test-utility = 178 (+1 drift) |

### 3.2 Differences

| # | Direction | Item | Evidence |
|---|---|---|---|
| 1 | Deployed, **not** in code or template | `POST /v1/admin/student_applications/{application_id}/financial-aid` (on `StudentApplicationServiceFunction`, JWT). No matching route in the function, so calls land on the router's not-found response [INFERRED, 08 R-4]; also the only deployed operation missing from `api-spec/openapi.yaml` | `apigateway get-export`, `get-resource --embed methods`; no event in `template.yaml`; only comments contain "financial-aid" in `SS/student_application_service/app.py` (routes at `:1136, 1184, 1238`) |
| 2 | In template/code, **not** deployed in prod (by design) | `POST /v1/test/reset-data`, `POST /v1/test/seed-data` (`TestUtilityServiceFunction`, condition `IsNotProd`) | `template.yaml:1158-1199`; not read (test tooling) |
| 3 | In code, no deployment | `PaymentProcessing/app.py` – stub with `pass` functions, no template resource, no routes | `PaymentProcessing/app.py:15-21` |
| 4 | Documented, not existing | `subscription/README.md` describes `GET /v1/subscription/products` and `POST /v1/subscription`; neither exists in code or API | `subscription/README.md` vs `subscription/app.py` |
| 5 | Comment vs behaviour | `payment_account/app.py:117-122` says the secret-bearing GET "must stay admin-only or internal-only"; it is deployed as Public with no code check | `payment_account/app.py:94-112`, `template.yaml:2894-2916` |
| 6 | Template vs deployed | Public `/v1/webhook/school` and `/v1/webhook/{accountName}` overlap; static path wins in API Gateway | `template.yaml:1321-1335, 2578-2592` |
| 7 | Stage | The same 179 methods are exposed on stage `dev` and stage `Stage` (same deployment `2k5nqi`); `Stage` had 0 requests in 30 days [CONFIRMED, 08 R-5] | `apigateway get-stages`; CloudWatch `AWS/ApiGateway Count` |
| 8 | Handled but never invoked | `WebhookFunction` handles `invoice.paid`, `customer.subscription.deleted`; neither the donations nor the programs endpoint is subscribed to them (programs: `customer.subscription.created/updated` only; re-enabled by the owner after Stripe auto-disabled it [OWNER-CONFIRMED, 08 Q-1], `enabled` on 2026-11-12 [CONFIRMED]) | `webhook/app.py:279-297`; `stripe webhook_endpoints list` |

## 4. Naming and versioning inconsistencies

| # | Observation | Examples |
|---|---|---|
| N-1 | Only `/v1`; no version strategy beyond the prefix; stage name `dev` is part of the production URL | `https://…/dev/v1/…` |
| N-2 | Singular vs plural collections for the same resource | `/v1/poll` (write) vs `/v1/polls` (list); `/v1/reference`; `/v1/subscription` vs `/v1/subscriptions`; `/v1/membership/application` vs `/v1/membership/applications`; `/v1/customer-stripe-account` vs `/v1/customer-stripe-accounts`; `/v1/payment-account` vs `/v1/payment-accounts`; `/v1/user/{userEmail}/votes` vs `/v1/users` |
| N-3 | Mixed case styles in paths | snake_case `/v1/student_applications`, `/v1/financial_aid_applications`; kebab-case `/v1/payment-statuses`, `/v1/cancellation-requests`, `/v1/my-children/attendance`, `/v1/customer-stripe-account` |
| N-4 | Admin functionality with and without an `/admin` prefix | `/v1/admin/...` for school and Ramadan config; no prefix for `GET /v1/announcements/all`, `GET /v1/membership/applications`, `GET /v1/subscription/cancellations`, `PUT /v1/subscription/cancellation`, `POST /v1/student_applications/{id}/approve|reject`, all `POST/PATCH/DELETE` on products/partners/categories/membership/payment-account |
| N-5 | Same resource at two prefixes for admin vs owner | `GET /v1/students` vs `GET /v1/admin/students`; `GET /v1/student_applications` vs `GET /v1/admin/student_applications` |
| N-6 | Path parameter naming/case differs | `{id}`, `{productId}`, `{partnerId}`, `{categoryName}`, `{accountName}`, `{subscriptionId}`, `{pollId}`, `{userEmail}`, `{email}` (camelCase) vs `{program_id}`, `{student_id}`, `{application_id}` (snake_case) |
| N-7 | Verbs/actions as sub-paths and singleton resources with write verbs | `PUT /v1/membership` (create), `PUT /v1/payment-account/…`, `DELETE /v1/subscription` (cancel request), `PUT /v1/subscriptions/{id}/resume`, `POST /v1/admin/waitlist/{id}/place` |
| N-8 | `DELETE` and `GET` carry identity in a body/query | `DELETE /v1/subscription` (body), `DELETE /v1/users/{email}/sub-roles` (body), `GET /v1/checkout/payment-methods?email=` |
| N-9 | Request keys are camelCase in one module and snake_case elsewhere | `customer_accounts` request `accountName`, `customerId` vs response `account_name`, `customer_id` |
| N-10 | Inconsistent pagination | `limit`+`offset` with `{items,total,limit,offset}` (school admin lists) vs `next_token` with `{items,next_token}` (legacy) vs `{polls,next_token}`, `{votes,next_token}`, `{schedules}`, `{receipts}`, bare arrays (`customer-stripe-accounts`, `payment-accounts`); some lists are unpaginated (`GET /v1/admin/cancellation-requests`, `GET /v1/customer-stripe-accounts`) |
| N-11 | Inconsistent error shape/codes | 401 vs 403 for missing identity differs by module (`payment_account` returns 403); raw exception/Stripe text in 500 bodies; 409 used in few places |
| N-12 | Two webhook URL styles | `/v1/webhook/{accountName}` (donations, programs) vs `/v1/webhook/school` |
| N-13 | Mixed handler frameworks | Powertools `APIGatewayRestResolver` (most), hand-written `if/elif` dispatch (`poll/app.py:39`), `path.includes` dispatch (`tax_receipt/app.ts:473-490`) |

## 5. Issues

| ID | Severity | Issue | Evidence | Impact |
|---|---|---|---|---|
| API-1 | Critical | Three payment-account GET routes are public; two return decrypted live/test Stripe secret keys and webhook secrets | `payment_account/app.py:94-112`; deployed auth NONE for `GET /v1/payment-accounts`, `GET /v1/payment-account/{accountName}` (`template.yaml:2894-2916`) | Full compromise of all three Stripe accounts by an anonymous caller. Keys and webhook secrets have not been rotated since the routes became public [OWNER-CONFIRMED, 08 Q-4]; past access cannot be checked (no access logs) |
| API-2 | Critical | Any authenticated user can set any user's `role` (including `Admin`) via `PUT /v1/users/{email}` or on create; no self/admin check on any `users` route; `GET /v1/users` lists all PII | `user/app.py:31, 105, 163-206, 134-160` | Privilege escalation to Admin on all legacy admin routes, incl. payment-account create/update/delete |
| API-3 | High | Identity taken from request body/query instead of the token: card listing, billing portal, cancellation request, customer-mapping CRUD, poll voting and vote history | `checkout/app.py:240, 283`; `subscription/app.py:88-99`; `customer_accounts/app.py:30-181`; `poll/app.py:321, 401` | Read other users' saved-card metadata, open their billing portal, vote as them, hijack `customer_id` mapping |
| API-4 | High | `membership_application` routes have no role/owner checks: anyone authenticated can list all applications (PII), set any application to `PENDING_PAYMENT`/`ACTIVE` (which sends official emails), or create applications for any registered email | `membership_application/app.py:180-331` | Approval workflow can be bypassed; PII exposure |
| API-5 | High | `Teacher` and `Accounting` roles pass `require_admin` on every school admin route, including `POST/DELETE /v1/identity/roles`, financial-aid approval and subscription cancellation | `SS/school_models_layer/school_models/api_helpers.py:29, 95-102`; `SS/identity_service/app.py:534, 593` | A teacher can grant themselves Admin (27 users hold `Teacher`, 08 Q-13 evidence). Not intended: teachers should not have admin access [OWNER-CONFIRMED, 08 Q-12] |
| API-6 | High | Public checkout endpoints accept a client-supplied full product object and `custom_price` (no min/max/currency whitelist, unbounded or negative quantity); `/v1/checkout/setup` is public and crashes (3-arg call to a 2-arg helper) | `checkout/app.py:103-175, 224`; `template.yaml:2505-2531` | Price tampering for non-membership products; abuse of Stripe creation; broken save-card route (not called by the portal [OWNER-CONFIRMED, 08 Q-15]) |
| API-7 | High | No role checks on content mutation: announcements create/update/delete, references create/update/delete, poll create/update/delete | `announcement/app.py:40, 134, 168`; `reference/app.py:83, 111, 152`; `poll/app.py:132, 230, 304` | Any member can publish/alter public content and polls |
| API-8 | High | Subscribers can change the amount of any of their subscriptions (including membership) to any positive value | `subscription/app.py:382-427` | Revenue tampering; no min/max |
| API-9 | High | `POST /v1/student_applications` does not verify that `student_id` belongs to the caller | `SS/student_application_service/app.py:741-884` | A parent can create/submit applications for other families' children |
| API-10 | Critical | Webhook handlers: `customer.subscription.updated` always raises (`.get("data", []).get("price")` on a list) so Stripe retries forever and membership/subscription state never updates; membership branch swallows errors with `finally: return`; no event-id de-duplication; school webhook drops `subscription.created` events lacking metadata | `webhook/app.py:455-457, 432-435`; `SS/stripe_webhook/app.py:99-118` | Stale membership/subscription state; duplicate stats/receipts |
| API-11 | High | No idempotency on money-moving calls: `PaymentIntent.create` (scheduler), book-fee charge and subscription creation inside open DB transactions, tax receipt creation | `donation_scheduler/app.py:186`; `SS/student_application_service/app.py:1849-1930`; `tax_receipt/app.ts:274-336` | Double charges/receipts on retry or timeout |
| API-12 | Medium | Client-supplied S3 `temp_key`/`banner_image_key`/`logo_image_key` is copied then deleted with no prefix check | `categories/app.py:119-146`; `partners/app.py:120-147`; `product/app.py:240-267` | An admin (or any caller passing the gate) can move/delete other objects in the bucket |
| API-13 | Medium | Broken or fragile routes: `PATCH /v1/categories/{name}` always 500 (`categories/app.py:306`); `PUT /v1/customer-stripe-account` 500 if both `customerId` and `previousCustomerIds` sent (`customer_accounts/app.py:131-144`); `POST /v1/poll` without `start_date` writes NULL into a GSI key (`poll/app.py:157`); `GET /v1/users` and `GET /v1/reference` pages can exceed 6 MB (350 KB inline pictures × 50) | as listed | Runtime 500s on normal use (the categories PATCH is not called by the portal [OWNER-CONFIRMED, 08 Q-15]) |
| API-14 | Medium | Unvalidated `return_url` used as Stripe success/cancel/portal URL | `checkout/app.py:155, 289`; `SS/financial_service/app.py:461-462`; `SS/book_fee_checkout/app.py:109-110` | Open redirect after payment |
| API-15 | Medium | Unvalidated pagination tokens (base64 JSON used as `ExclusiveStartKey`); inconsistent pagination; scans for most lists | `announcement/app.py:70`; `user/app.py:141`; `categories/app.py:163-165` | Forged keys, 500s, full-table scans |
| API-16 | Medium | Test mode silently falls back to live Stripe keys in checkout, public-key route, webhook, subscription, scheduled-donation, donation scheduler, school Stripe service and book-fee checkout | `checkout/app.py:64`; `payment_account/app.py:134`; `webhook/app.py:37-38`; `subscription/app.py:60-61`; `SS/stripe_service/app.py:45-49` | Real charges while "testing" |
| API-17 | Medium | `log_event=True` on all Powertools handlers logs the full API Gateway event (JWT, body, PII); on `payment_account` it logs secret keys on create/update | `payment_account/app.py:220`; `user/app.py:283`; `SS/stripe_webhook/app.py:376` | Secrets and PII in CloudWatch with no expiry |
| API-18 | Medium | Public `GET /v1/products` returns raw items (incl. `account_name`, donation stats, inactive products) and falls back to a full scan; `GET /v1/announcements` ignores `audience` and `expires_at` | `product/app.py:270-336`; `announcement/app.py:58-90` | Information disclosure; members-only content visible to all |
| API-19 | Medium | Duplicate stripe-customer creation races and unconditioned writes (`put_item` overwrite) for customer mapping and payment accounts | `checkout/app.py:70-100`; `payment_account/app.py:155-169` | Duplicate Stripe customers; silent overwrite of live keys |
| API-20 | Medium | Approvals/cancellations drive multi-system effects (Stripe, RDS, SES) with no compensation; SES failures swallowed; membership email text says "payment received" for unrelated statuses | `SS/financial_service/app.py:1543-1626`; `membership_application/app.py:127-134` | Inconsistent state and wrong customer communication |
| API-21 | Low | Deployed route with no implementation (`…/financial-aid`) | see 3.2 #1 | Dead/undocumented attack surface |
| API-22 | Low | DELETE with request body and GET with email query parameters | N-8 | Proxies/clients may drop bodies; PII in URLs and access logs |
| API-23 | Low | Dead config and unused env vars (`KMS_KEY_ARN` set on functions that never read it (confirmed for checkout, membership, partners, stripe_service, book_fee_checkout); `SES_SENDER`/`ADMIN_EMAIL`/`APPLICATIONS_TABLE` on `SubscriptionFunction`; `PaymentProcessing` stub) | `checkout/app.py:49`, `membership/app.py:55`, `partners/app.py:50`, `template.yaml:2124-2125` | Misleading configuration |

## 6. Open Questions

None remaining. Q1–Q9 were resolved on 2026-11-12 (08 Q-11, Q-13, Q-14, Q-15, Q-21; R-4, R-7, R-9). Q7 (per-route traffic) was dropped: no data source exists (08 §8, "Not carried forward"). The role-assignment answer conflicts with the code; see 08 conflict C-2.

# CR-7: Gaps found in M3 (the email at first sign-in, default roles and the first Admin)

**Date:** 2026-12-13. **Status:** accepted by the owner (P7-1, P7-2).
**Why:** M3 builds the JIT user and RBAC (02 C-16, §2; 01 A-4). Two things the binding docs need are not specified:
where the API gets the user's email at first sign-in, and how the default roles and the first Admin reach a
deployed database. And 06 contradicts itself on `async def` (P7-3).

## 1. Owner answers

| ID | Gap | Question | Answer |
|---|---|---|---|
| P7-1 | Email at JIT | `app_user.email` is NOT NULL (`ck_app_user_email_required`) and 05 §2 links migrated users by email at first sign-in, but a Cognito access token carries no email, C-16 uses only `sub`, and `api` may call no Cognito admin API. Where does the email come from? | **A Pre Token Generation trigger** adds `email` to the access token, only when the address is verified |
| P7-3 | `async def` | 06 §2.7 requires `RequestContext` and `BodyLimit` as pure ASGI middlewares, whose `__call__` (and wrapped `send`/`receive`) must be `async def`, but B-2 and T-ARC-03 allow only `raw_body` | **A second documented exception:** the module `app/api/middleware.py` |
| P7-2 | Default roles, first Admin | 02 §2 calls the default roles seed data (`role.is_system`) but nothing puts them in a deployed database, and only `rbac.manage` can assign a role, so no one can become the first Admin | **A data migration** seeds the 5 default roles; **`migrate`** assigns Admin to one named user while nobody holds `rbac.manage` |

## 2. Design

### 2.1 The email claim (P7-1)

| Area | Before | Now |
|---|---|---|
| Cognito triggers | PreSignUp, UserMigration (cutover only) | Adds **Pre Token Generation, event version `V2_0`** (access token customisation, available on Essentials). Handler in `auth_triggers` (stdlib only, no AWS call): when `userAttributes.email_verified` is `"true"`, it adds the claim `email` (the lower-cased attribute) to the access token; otherwise it adds nothing. It never changes scopes or groups |
| Claims the API reads (02 C-16) | `sub` only | `sub` identifies the caller on every request. `email` is read only to create or link the `app_user` row and to keep `app_user.email` equal to Cognito's. Both are scalar claims. Permissions still come from Postgres on every request |
| JIT (01 A-4) | Create `app_user` from `sub` | In one transaction: (1) a row with this `cognito_sub` → use it; if the token's `email` differs from the stored one and no other row holds it, update it. (2) Else a row with this email and `cognito_sub IS NULL` (a migrated user, 05 §9) → set its `cognito_sub`. (3) Else insert a new row with `sub` and `email`. Concurrent first calls of one user converge on the unique `cognito_sub` (the loser re-reads) |
| Refusals | – | No `email` claim and no row for the `sub` → 403 `email_unverified`. The email belongs to a row with another `cognito_sub` (the Cognito user was deleted and re-created) → 409 `identity_conflict`; an admin resolves it. A `disabled` or `anonymised` user → 403 `account_disabled` |
| `auth-triggers` IAM | `ListUsers` on its pool | Unchanged: the new handler calls nothing |

### 2.2 Default roles and the first Admin (P7-2)

| Area | Now |
|---|---|
| Default roles | Alembic data migration `0002` inserts the five roles of 02 §2 with `is_system = true` and their permissions: **Admin** all 16; **SchoolAdmin** `school.read`, `school.medical`, `school.setup`, `school.enrolment`, `school.aid`, `school.finance`, `school.attendance`, `ops_alerts.read`; **Accounting** `school.read`, `school.aid`, `school.finance`; **Committee** `content.manage`, `membership.review`; **Teacher** `school.read`, `school.medical`, `school.attendance` (own classrooms: backlog G-26). A role whose name already exists is left alone, so an edited default is never overwritten. Later changes to the defaults are new data migrations |
| `self` and `any` | `self` and "any signed-in" are not stored permissions: every active signed-in user holds them. A role holds only the 16 other permissions, and `GET /v1/admin/permissions` lists those 16 |
| System roles | Editable (name, permissions, program types); `DELETE` answers 409 `system_role` |
| First Admin | The `migrate` function accepts an optional event field `bootstrap_admin_email`. After the upgrade, in its own transaction, it assigns the **Admin** role to the `app_user` with that email **only if no user holds a role with `rbac.manage`**. Result field `bootstrap_admin`: `assigned`, `admin_exists` or `user_not_found` (the user signs in once first, so JIT has created the row). The email is never logged. CI runs it once per environment from a manual workflow (M16); in a dev stack the developer invokes it |
| Audit | The assignment is a `role.assigned` audit event with `actor_type = system` once audit events exist (M14.4) |

### 2.3 `async def` in the middlewares (P7-3)

B-2 keeps its intent: routes, dependencies, services, repositories and adapters are sync, so a call path is all
sync. The two ASGI middlewares of §2.7 are the second exception, as a whole module (`app/api/middleware.py`):
they do no I/O of their own and call no service; they only wrap `receive` and `send`. T-ARC-03 allow-lists that
module and the `raw_body` dependency, nothing else.

## 3. Edits

00 ADR-08 decision; 01 A-4, §5.1, §7 Cognito row; 02 C-16, §2; 05 DBML `role.is_system` note; 06 §1 tree
(`auth_triggers.py`), §3 Cognito triggers and Migrations rows, B-2; 07 T-FR-01, T-ARC-03. The binding text points here where it
says otherwise.

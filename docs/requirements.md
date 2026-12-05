# Sabeel System Requirements

Functional and non-functional requirements for the three core Sabeel systems, **Donations**, **School**, and **Membership**, plus the shared **Access Control** (RBAC) they all rely on.

Derived from the current codebase (`template.yaml` and each module). Format follows the Hello Interview delivery framework:

- **Functional:** "Users should be able to…" — what the system does, stated from the point of view of the person it affects (donor, parent, admin, and so on). Automatic behaviour is still functional, for example "Donors should be charged automatically…".
- **Non-functional:** "The system should…" — the qualities it must have (consistency, security, latency, availability, scale). Only qualities use this wording.

> **"Admins" and "Teachers":** These are not fixed roles. They mean any user whose roles grant the permission needed for that action (see [Access Control](#4-access-control-shared)).

> **Note:** Latency, availability, and peak-load targets are proposals. The repo has no stated SLAs, and current volume is small (~580 emails/month). Confirm or adjust them.

---

## 1. Donations

### Functional

1. Donors should be able to make a one-time donation through a Stripe checkout.
2. Donors should be able to set up a recurring donation (subscription), and pause, resume, change or cancel it.
3. Donors should be able to schedule donations on chosen dates (for example, Ramadan nights) and cancel the dates that haven't been charged yet.
4. Donors should be able to save and manage payment methods and open the Stripe customer portal.
5. Donors should be able to browse donation categories and products (causes, partner campaigns).
6. Donors should be able to view and download their tax receipts.
7. Donors should get an email when a scheduled donation fails.
8. Admins should be able to manage categories, products, partners and banner/logo images.
9. Admins should be able to set the Ramadan start and end dates for each year.
10. Admins should be able to manage multiple Stripe accounts (keys, public keys) and link donors to them.
11. Admins should be able to view all subscriptions and cancellation requests.
12. Donors should be charged automatically for each scheduled donation on the day it is due.
13. Donors should see their donation and subscription status updated when Stripe reports a change.
14. Donors should get a tax receipt for each completed donation, and one combined receipt per year.

### Non-functional

1. The system should charge a donation exactly once, even when a job retries or a webhook arrives more than once.
2. The system should never lose a payment or receipt record (strong consistency and durability for money data).
3. The system should never store card data; Stripe holds it, and Stripe secret keys are encrypted with KMS.
4. The system should check Stripe webhook signatures and reject events that fail.
5. The system should handle Ramadan spikes, especially the last 10 nights and Laylat al-Qadr, at about 10× normal traffic without failures.
6. The system should respond to checkout and portal requests in under 1 second.
7. The system should produce tax receipts that meet CRA requirements for registered charities.
8. The system should run the daily scheduler to completion, and a failure on one donor should not stop the others.

---

## 2. School

### Functional

1. Parents should be able to create an account and add their children as students.
2. Parents should be able to create, edit, submit and withdraw a student application.
3. Parents should be able to attach a payment method to an application.
4. Parents should be able to apply for financial aid and upload supporting documents.
5. Parents should be able to view and pay book fees.
6. Parents should be able to request that an enrollment be cancelled.
7. Parents should be able to view their children's attendance.
8. Admins should be able to manage programs, academic terms, schedules and classrooms.
9. Admins should be able to review applications (approve, reject, record a teacher assessment, waive the book fee).
10. Admins should be able to manage enrollments, including moving a student to another classroom.
11. Admins should be able to manage the waitlist (place, cancel, reset an entry).
12. Admins should be able to approve or deny financial aid and cancellation requests.
13. Admins should be able to mark book fees as paid or exempt, and view payment statuses.
14. Admins should be able to assign teachers to classrooms.
15. Teachers and admins should be able to record class sessions and take attendance.
16. Waitlisted students should be placed into open seats automatically, oldest first, within age and capacity limits.
17. Parents should have their tuition subscriptions started automatically once due, and ended at term end when a cancellation request is denied.
18. Parents should see tuition payment status updated when Stripe reports a change.
19. Parents should be able to see the discount on each application and enrollment, and why it applies.
20. Admins should be able to grant a discount percentage when approving financial aid.
21. Admins should be able to configure discounts (percentages, priority, eligibility), attach them to or detach them from programs, and adjust them, without a code release.
22. Admins should be able to add new kinds of discounts beyond financial aid, teacher-parent and sibling.
23. Students should only get the discounts attached to their program. Some programs, such as Hafiz, have no discounts.
24. Students should get at most one tuition discount per program, the one with the highest priority. The default order is financial aid, then teacher-parent, then sibling.
25. Parents who teach should get a teacher-parent discount for their children, by default 40% if the parent teaches in the same program type (weekday or weekend), or 25% if they only teach in the other type.
26. Siblings should get a sibling discount, by default on weekday programs only. Among a parent's children in the same program, ranked by who submitted first, the first gets 0%, the second 20%, and every other child 40%.
27. Parents should get discounts on tuition only. Book fees are paid or exempted separately (FR 13).
28. Parents should have an application's submission held until its linked financial aid application has been decided.
29. Students and their siblings should have their discounts recalculated whenever an input changes: an application is submitted, approved, rejected or withdrawn, an enrollment is cancelled, financial aid is decided, a teacher is assigned to or removed from a classroom, or a discount is changed, attached or detached.
30. Parents should see a discount change applied to their live tuition subscription from the next bill.

### Non-functional

1. The system should never put more students in a classroom than it holds, or enroll the same student in a program twice, even when requests run at the same time.
2. The system should keep enrollment and payment data strongly consistent (relational database with transactions).
3. The system should process placement requests reliably, with retries and a dead-letter queue.
4. The system should keep financial aid documents private: stored encrypted, accessed only through short-lived links, and visible only to the parent who uploaded them and to admins.
5. The system should only let a parent see their own children, applications and payments.
6. The system should handle the enrollment-season rush at the start of each term without errors.
7. The system should process each Stripe event once, with charges and webhooks safe to repeat.
8. The system should respond to most admin and parent requests in under 1 second.
9. The system should calculate discounts from one shared set of rules, so the same inputs always give the same discount.
10. The system should recalculate discounts safely under concurrent changes. For example, two siblings approved at the same time must still end up with different tiers.
11. The system should keep the discount shown to parents and the discount charged in Stripe the same, and detect and fix any mismatch within 1 day.
12. The system should record every discount change (old and new percentage, reason, time) so a parent's billing question can be answered.

---

## 3. Membership

### Functional

1. Users should be able to sign up, verify their email, sign in and reset their password.
2. Users should be able to view and update their profile.
3. Users should be able to apply for membership (member or associate), listing dependants and two references.
4. Users should be able to view the status of their membership application.
5. Approved applicants should be able to pay their membership fee through Stripe.
6. Members should be able to vote in polls and view announcements.
7. Admins should be able to review applications and approve or reject them.
8. Admins should be able to manage users, membership status and roles.
9. Admins should be able to set the membership fee, product and billing interval.
10. Admins should be able to manage references, polls and announcements.
11. Applicants should get an email when their application is received and when its status changes (approved / pending payment, rejected).
12. Users should not be able to sign up with a phone number already on another account.
13. Users should have their user record created when they confirm their email, and their parent record created on first sign-in.
14. Members should have polls opened and closed for them automatically on schedule.

### Non-functional

1. The system should make sure only Cognito-authenticated users reach the API, and only users with the right permission reach admin actions.
2. The system should keep personal data (name, phone, dependants) private and handle it in line with Canadian privacy law (PIPEDA).
3. The system should deliver sign-up, verification and password-reset emails within 1 minute, and log their delivery so it can be confirmed.
4. The system should keep sign-up working if a sign-up trigger fails, for example a database error.
5. The system should count one vote per member per poll.
6. The system should keep membership status consistent with Stripe payment status.
7. The system should be available 99.9% of the time. Availability matters more than consistency for announcements and polls, but not for membership status.

---

## 4. Access Control (shared)

Role-based access control (RBAC). Developers define a fixed list of permissions. Admins build their own roles from that list and assign them to users.

### Functional

1. Admins should be able to view the full list of available permissions, grouped by system.
2. Admins should be able to create, rename, edit and delete roles by choosing permissions from the list.
3. Admins should be able to assign one or more roles to a user, and remove them.
4. Admins should be able to see which users hold a role, and which roles and permissions a user has.
5. Users should only see the screens and actions their permissions allow.
6. Every signed-in user should be able to use self-service actions (own profile, donations, children, applications, membership, voting) without needing a role.
7. Admins should have one built-in Super Admin role with every permission, which can't be edited or deleted.
8. Admins should not be able to make a change that would leave no user with the Super Admin role.
9. Users should get the combined permissions of all their roles.

### Non-functional

1. The system should check permissions on the server for every request and deny by default.
2. The system should let users see and change only their own records unless a permission grants wider access (for example, a parent sees only their own children).
3. The system should apply role and permission changes within 1 minute, including removing access.
4. The system should log every role, permission and role-assignment change (who, what, when) and keep the log for at least 1 year.
5. The system should only let developers add or change permissions, through a code release. Admins can't create new permissions.

---

## Known gaps

| Requirement | Current state |
|---|---|
| Membership NFR 3: log email delivery | Not met. SES delivery logging is not enabled on the Cognito pool, so a sent email can't be confirmed. |
| School NFR 9: one shared set of discount rules | Not met. The discount logic is duplicated across the student application, classroom enrollment, and financial services. |
| School FR 21–23: configurable discounts | Not met. The discount kinds, the 40/25% teacher and 0/20/40% sibling rates, and which programs get discounts are hard-coded. |
| Donations NFR 1: charge exactly once | Needs checking. Idempotency keys appear in the school Stripe code but not in the donation scheduler or checkout. |

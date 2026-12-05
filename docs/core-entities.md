# Sabeel Core Entities

The core entities for the Donations, School, and Membership systems and shared Access Control, derived only from [requirements.md](requirements.md). They are not taken from the current database schema or OpenAPI spec.

This is a first draft of the nouns the system is built around, not a full data model. Fields and schemas come later.

- **FR** = functional requirement, **NFR** = non-functional requirement (numbers refer to `requirements.md`).
- **D** = Donations, **S** = School, **M** = Membership, **A** = Access Control.

---

## 1. Shared (used by all three systems)

| Entity | What it is | Relationships | From |
|---|---|---|---|
| **User** | Anyone who can sign in: donor, parent, member, teacher, admin. | Has many Roles. Can be a Parent of Students, hold a Membership, make Donations. | M-FR 1–2, 8, S-FR 1 |
| **Role** | A named set of Permissions that an admin creates (for example "Finance Team", "Teacher"). Includes one built-in, locked Super Admin role. | Many-to-many with User. Many-to-many with Permission. | A-FR 2–4, 7–9, M-FR 8 |
| **Permission** | One action the system allows, defined by developers in code (for example `school.attendance.record`, `donations.subscriptions.view`). Admins can't create them. | Many-to-many with Role. | A-FR 1–2, 5, A-NFR 1, 5 |
| **AuditLog** | A record of who changed a role, a role's permissions, or a user's roles, and when. | Belongs to the User who made the change. Points to the changed Role or User. | A-NFR 4 |
| **PaymentAccount** | A Stripe account the organization receives money through. Secret keys are stored encrypted. | Has many Customers, Products, Payments. | D-FR 10, D-NFR 3 |
| **Customer** | A User's identity in one PaymentAccount (the Stripe customer). | Belongs to one User and one PaymentAccount. Has many PaymentMethods. | D-FR 4, 10 |
| **PaymentMethod** | A saved card or bank account, stored as a Stripe reference only, never card data. | Belongs to a Customer. Used by Subscriptions, schedules and applications. | D-FR 4, S-FR 3, D-NFR 3 |
| **Product** | Something that can be paid for: a donation cause, partner campaign, membership plan, tuition, or book fee. | Belongs to a PaymentAccount. Has many Prices. Optionally belongs to a Category or Partner. | D-FR 5, 8, M-FR 9 |
| **Price** | An amount and billing interval for a Product (one-time, monthly, yearly). | Belongs to a Product. | M-FR 9, D-FR 2 |
| **Payment** | One charge attempt and its result. Carries an idempotency key so each charge happens only once. | Belongs to a Customer. Linked to whatever it pays for (Donation, BookFee, Membership, Subscription). | D-NFR 1–2, S-NFR 7, M-FR 5 |
| **Subscription** | A recurring charge: a recurring donation, membership dues, or tuition. | Belongs to a Customer and a Price. Has many Payments. | D-FR 2, S-FR 17, M-NFR 6 |
| **CancellationRequest** | A request to end a Subscription or Enrollment, which an admin approves or denies. | Belongs to a User. Targets a Subscription or Enrollment. | D-FR 11, S-FR 6, 12 |
| **WebhookEvent** | An incoming Stripe event, recorded so each one is processed only once. | Belongs to a PaymentAccount. Updates Payments and Subscriptions. | D-FR 13, D-NFR 1, 4, S-NFR 7 |
| **Notification** | An email sent to a User, with its delivery status so it can be confirmed. | Belongs to a User. Optionally linked to what triggered it. | M-FR 11, M-NFR 3, D-FR 7 |
| **File** | An uploaded file: financial aid document, banner, or logo. Private files are only reachable through short-lived links. | Owned by a User. Attached to a FinancialAidApplication, Category, Product, or Partner. | S-FR 4, S-NFR 4, D-FR 8 |

---

## 2. Donations

| Entity | What it is | Relationships | From |
|---|---|---|---|
| **Category** | A grouping of causes (for example Zakat, Masjid Building). | Has many Products. | D-FR 5, 8 |
| **Partner** | An outside organization the center runs campaigns with. | Has many Products. | D-FR 5, 8 |
| **Donation** | A single gift: one-time, one instance of a recurring donation, or one scheduled date. | Belongs to a User and a Product. Paid by one Payment. Included in a TaxReceipt. | D-FR 1–3, 14 |
| **DonationSchedule** | A donor's plan to give on chosen dates (for example, each night of Ramadan). | Belongs to a User, a Product, and a PaymentMethod. Has many ScheduledDonations. | D-FR 3, 12 |
| **ScheduledDonation** | One planned date in a DonationSchedule, with its status: pending, charged, failed, or cancelled. | Belongs to a DonationSchedule. Creates a Donation when charged. | D-FR 3, 7, 12, D-NFR 8 |
| **RamadanPeriod** | Ramadan's start and end dates for a given year. | Used to pick dates for DonationSchedules. | D-FR 9 |
| **TaxReceipt** | An official receipt for one Donation, or the yearly total for a donor. | Belongs to a User. Covers one or more Donations. | D-FR 6, 14, D-NFR 7 |

---

## 3. School

| Entity | What it is | Relationships | From |
|---|---|---|---|
| **Student** | A child enrolled, or applying, in the school. | Belongs to a parent (User). Has Applications, Enrollments, and AttendanceRecords. | S-FR 1, S-NFR 5 |
| **Program** | A course of study offered (for example Quran, Arabic, Weekend School). Its type is weekday, weekend, or Hafiz. It may have no discounts. | Has many Classrooms. Linked to a tuition Product. Has the DiscountRules attached to it. | S-FR 8, 21, 23 |
| **AcademicTerm** | A period that classes run in, with start and end dates. | Has many Classrooms and Enrollments. | S-FR 8, 17 |
| **Classroom** | A class section with a capacity, age range, and teacher. | Belongs to a Program and an AcademicTerm. Has a ClassSchedule, a teacher (User), and Enrollments. | S-FR 8, 16, S-NFR 1 |
| **ClassSchedule** | The weekly days and times a Classroom meets. | Belongs to a Classroom. | S-FR 8 |
| **StudentApplication** | A parent's request to place a Student in a Program. Moves from draft to submitted, then approved, rejected, or withdrawn. | Belongs to a Student and a Program. Has a PaymentMethod and optionally a TeacherAssessment. | S-FR 2–3, 9 |
| **TeacherAssessment** | A teacher's evaluation of an applicant (for example, level placement). | Belongs to a StudentApplication. | S-FR 9 |
| **Enrollment** | A Student's seat in a Classroom for a term. | Belongs to a Student and a Classroom. Paid by a tuition Subscription. | S-FR 10, 17, S-NFR 1 |
| **WaitlistEntry** | A Student waiting for a seat in a Program, served oldest first. | Belongs to a Student and a Program. Becomes an Enrollment when placed. | S-FR 11, 16, S-NFR 3 |
| **FinancialAidApplication** | A parent's request for reduced tuition, which an admin approves (with a granted discount percentage) or denies. | Belongs to a parent (User) and a Student or Enrollment. Has many Files. | S-FR 4, 12, 20, 28 |
| **DiscountRule** | A kind of tuition discount configured by admins (for example financial aid, teacher-parent, sibling), with its priority and percentages. | Attached to many Programs. Used to calculate AppliedDiscounts. | S-FR 21–27, S-NFR 9 |
| **AppliedDiscount** | The discount a Student currently gets for a Program: its type, percentage, and reason, with a history of changes. | Belongs to a StudentApplication or Enrollment. Comes from one DiscountRule. Mirrored on the tuition Subscription. | S-FR 19, 29–30, S-NFR 10–12 |
| **BookFee** | A one-time fee for books. It can be paid, waived, or marked exempt. | Belongs to a StudentApplication or Enrollment. Paid by a Payment. | S-FR 5, 9, 13 |
| **ClassSession** | One meeting of a Classroom on a specific date. | Belongs to a Classroom. Has many AttendanceRecords. | S-FR 15 |
| **AttendanceRecord** | Whether a Student was present, absent, or late at a ClassSession. | Belongs to a ClassSession and a Student. | S-FR 7, 15 |

---

## 4. Membership

| Entity | What it is | Relationships | From |
|---|---|---|---|
| **MembershipPlan** | A type of membership (member or associate) with its fee and billing interval. | Linked to a Product and Price. | M-FR 3, 9 |
| **MembershipApplication** | A User's request to join. Moves from pending review to pending payment, then active, or to rejected. | Belongs to a User and a MembershipPlan. Has Dependants and References. | M-FR 3–4, 7, 11 |
| **Dependant** | A family member covered by a membership. | Belongs to a MembershipApplication or Membership. | M-FR 3 |
| **Reference** | A person who vouches for an applicant. | Belongs to a MembershipApplication. | M-FR 3, 10 |
| **Membership** | A User's active membership, with its status and dates. | Belongs to a User and a MembershipPlan. Paid by a Subscription or Payment. | M-FR 5, 8, M-NFR 6 |
| **Poll** | A question members vote on, with open and close dates. | Has many PollOptions and Votes. | M-FR 6, 10, 14 |
| **PollOption** | One answer choice in a Poll. | Belongs to a Poll. | M-FR 6 |
| **Vote** | A member's choice in a Poll, limited to one per member per poll. | Belongs to a Poll, a PollOption, and a User. | M-FR 6, M-NFR 5 |
| **Announcement** | A news item shown to members. | Created by an admin (User). | M-FR 6, 10 |

---

## 5. Design notes

1. **One payment model for everything.** Donations, tuition, book fees, and membership dues all go through the shared Product, Price, Payment, and Subscription entities. This keeps Stripe handling, webhooks, and the charge-once guarantee in one place.
2. **Permissions decide what, ownership decides which.** Roles are admin-built sets of Permissions, and a User gets the combined permissions of all their roles. Being a parent, member, or donor is not a role: it comes from the User's own records (their Students, Membership, Donations), and every User can manage their own records. Roles are only needed for staff access, such as teachers or finance staff.
3. **One cancellation flow.** Recurring donations and school enrollments share one CancellationRequest entity.
4. **WebhookEvent, Payment idempotency, Notification, and AuditLog exist to meet non-functional requirements.** They cover charging once, processing each event once, confirming emails were delivered, and tracking access changes.
5. **Teacher is a role, not an entity.** A teacher is a User with a role that grants teaching permissions. Classroom assignment decides which classes they can act on.

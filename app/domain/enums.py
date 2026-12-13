"""The closed status sets of 05: one ``StrEnum`` per Postgres ENUM type, in DBML order.

The database type of ``FooBar`` is ``app.foo_bar`` (``app.db.models.base.pg_enum``). Adding a
value is its own migration step (``ALTER TYPE … ADD VALUE``, 05 §2).
"""

from enum import StrEnum


class AppUserStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"
    ANONYMISED = "anonymised"


class ProgramType(StrEnum):
    WEEKDAY = "weekday"
    WEEKEND = "weekend"
    HAFIZ_BOYS = "hafiz_boys"
    HAFIZ_GIRLS = "hafiz_girls"


class WeekendDay(StrEnum):
    SATURDAY = "saturday"
    SUNDAY = "sunday"


class ProgramStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    ARCHIVED = "archived"


class StripeSyncStatus(StrEnum):
    PENDING = "pending"
    SYNCED = "synced"
    FAILED = "failed"


class TermType(StrEnum):
    FALL = "fall"
    WINTER = "winter"


class StudentGender(StrEnum):
    FEMALE = "female"
    MALE = "male"


class ApplicationType(StrEnum):
    NEW = "new"
    TRANSITION = "transition"
    RENEWAL = "renewal"


class ApplicationStatus(StrEnum):
    CREATED = "created"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    CANCELLED = "cancelled"


class BookFeeExemption(StrEnum):
    NONE = "none"
    AUTOMATIC = "automatic"
    MANUAL = "manual"


class WaitlistStatus(StrEnum):
    WAITING = "waiting"
    PLACED = "placed"
    CANCELLED = "cancelled"


class EnrollmentStatus(StrEnum):
    PENDING_CONFIRMATION = "pending_confirmation"
    ACTIVE = "active"
    DROPPED = "dropped"
    COMPLETED = "completed"


class AttendanceStatus(StrEnum):
    PRESENT = "present"
    ABSENT = "absent"
    EXCUSED = "excused"
    LATE = "late"


class AidStatus(StrEnum):
    SUBMITTED = "submitted"
    APPROVED = "approved"
    DENIED = "denied"


class BookFeeStatus(StrEnum):
    PENDING = "pending"
    PAYMENT_FAILED = "payment_failed"
    PAID = "paid"
    EXEMPT = "exempt"
    PARTIALLY_REFUNDED = "partially_refunded"
    REFUNDED = "refunded"
    DISPUTED_LOST = "disputed_lost"
    VOID = "void"


class RequestStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    DENIED = "denied"


class DiscountType(StrEnum):
    FINANCIAL_AID = "financial_aid"
    TEACHER = "teacher"
    SIBLING_TIER = "sibling_tier"


class RecordStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class StripeAccountPurpose(StrEnum):
    DONATIONS = "donations"
    MEMBERSHIP = "membership"
    SCHOOL = "school"


class StripeAccountStatus(StrEnum):
    PENDING = "pending"
    ACTIVE = "active"
    DEACTIVATED = "deactivated"


class AttemptKind(StrEnum):
    DONATION = "donation"
    DONATION_SUBSCRIPTION = "donation_subscription"
    MEMBERSHIP_SUBSCRIPTION = "membership_subscription"
    SCHEDULED_DONATION = "scheduled_donation"
    BOOK_FEE_OFFSESSION = "book_fee_offsession"
    BOOK_FEE_CHECKOUT = "book_fee_checkout"
    SETUP = "setup"


class AttemptStatus(StrEnum):
    PENDING = "pending"
    OPEN = "open"
    REQUIRES_ACTION = "requires_action"
    PROCESSING = "processing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELED = "canceled"


class SubscriptionKind(StrEnum):
    TUITION = "tuition"
    DONATION = "donation"
    MEMBERSHIP = "membership"


class SubscriptionStatus(StrEnum):
    SCHEDULED = "scheduled"
    CREATING = "creating"
    INCOMPLETE = "incomplete"
    INCOMPLETE_EXPIRED = "incomplete_expired"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    UNPAID = "unpaid"
    CANCELED = "canceled"


class RefundStatus(StrEnum):
    PENDING = "pending"
    REQUIRES_ACTION = "requires_action"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELED = "canceled"


class DisputeStatus(StrEnum):
    WARNING_NEEDS_RESPONSE = "warning_needs_response"
    WARNING_UNDER_REVIEW = "warning_under_review"
    WARNING_CLOSED = "warning_closed"
    NEEDS_RESPONSE = "needs_response"
    UNDER_REVIEW = "under_review"
    WON = "won"
    LOST = "lost"


class StripeEventStatus(StrEnum):
    RECEIVED = "received"
    PROCESSED = "processed"
    IGNORED = "ignored"
    FAILED = "failed"
    REJECTED_UNKNOWN_ACCOUNT = "rejected_unknown_account"
    REJECTED_PENDING = "rejected_pending"
    REJECTED_DEACTIVATED = "rejected_deactivated"
    REJECTED_MODE = "rejected_mode"
    REJECTED_BAD_CONTEXT = "rejected_bad_context"


class OutboxStatus(StrEnum):
    PENDING = "pending"
    SENDING = "sending"
    DONE = "done"
    PAUSED = "paused"
    DEAD = "dead"


class ProductType(StrEnum):
    DONATION = "donation"
    MEMBERSHIP = "membership"
    PARTNER = "partner"


class ProductStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    ARCHIVED = "archived"


class Audience(StrEnum):
    PUBLIC = "public"
    MEMBERS = "members"
    HIDDEN = "hidden"


class PriceMode(StrEnum):
    FIXED = "fixed"
    FLEXIBLE = "flexible"


class BillingInterval(StrEnum):
    ONE_TIME = "one_time"
    MONTH = "month"
    YEAR = "year"


class MembershipType(StrEnum):
    MEMBER = "member"
    ASSOCIATE = "associate"


class MembershipApplicationStatus(StrEnum):
    SUBMITTED = "submitted"
    PENDING_PAYMENT = "pending_payment"
    ACTIVE = "active"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class MembershipStatus(StrEnum):
    ACTIVE = "active"
    PAST_DUE = "past_due"
    ENDED = "ended"


class ScheduleStatus(StrEnum):
    ACTIVE = "active"
    CANCELLED = "cancelled"
    COMPLETED = "completed"


class ScheduleItemStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ReceiptType(StrEnum):
    INDIVIDUAL = "individual"
    AGGREGATE = "aggregate"


class ReceiptStatus(StrEnum):
    ISSUED = "issued"
    VOIDED = "voided"


class PollStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    CLOSED = "closed"


class AnnouncementStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class MediaPurpose(StrEnum):
    AVATAR = "avatar"
    STUDENT_PHOTO = "student_photo"
    BANNER = "banner"
    LOGO = "logo"
    REFERENCE_PHOTO = "reference_photo"
    HOMEWORK = "homework"
    AID_DOCUMENT = "aid_document"
    TAX_RECEIPT_PDF = "tax_receipt_pdf"


class MediaBucket(StrEnum):
    PRIVATE = "private"
    PUBLIC_MEDIA = "public_media"


class MediaStatus(StrEnum):
    PENDING_UPLOAD = "pending_upload"
    READY = "ready"
    DELETED = "deleted"


class IdempotencyState(StrEnum):
    IN_FLIGHT = "in_flight"
    COMPLETED = "completed"


class NotificationStatus(StrEnum):
    QUEUED = "queued"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"
    SUPPRESSED = "suppressed"
    BOUNCED = "bounced"
    COMPLAINED = "complained"


class ActorType(StrEnum):
    USER = "user"
    SYSTEM = "system"
    STRIPE = "stripe"

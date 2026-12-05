"""Metric names and dimensions: the allow-list of 04 §2.3 (06 §2.7, B-11).

Stub: the enums fix the names so cardinality cannot grow by accident. The EMF emitter (Powertools
Metrics, namespace ``Sabeel``, flushed once per invocation) arrives with the first metric (M3/M4).
Only the custom series are listed; AWS-native metrics cost nothing and are not emitted by the app.
"""

from collections.abc import Mapping
from enum import StrEnum


class Metric(StrEnum):
    """Custom EMF metric names (04 §2.3)."""

    PAYMENT_SUCCEEDED = "PaymentSucceeded"
    PAYMENT_FAILED = "PaymentFailed"
    STRIPE_EVENT_OUTCOME = "StripeEventOutcome"
    STRIPE_EVENT_INGEST_LAG = "StripeEventIngestLag"
    STRIPE_EVENT_PROCESS_LAG = "StripeEventProcessLag"
    STRIPE_API_LATENCY = "StripeApiLatency"
    API_LATENCY = "ApiLatency"
    STRIPE_API_ERROR = "StripeApiError"
    STRIPE_PERMISSION_ERROR = "StripePermissionError"
    DESTINATION_ENABLED = "DestinationEnabled"
    OUTBOX_PENDING = "OutboxPending"
    OUTBOX_OLDEST_AGE_SECONDS = "OutboxOldestAgeSeconds"
    OUTBOX_DEAD = "OutboxDead"
    RECONCILIATION_MISMATCH = "ReconciliationMismatch"
    NOTIFICATION_OUTCOME = "NotificationOutcome"
    JOB_COMPLETED = "JobCompleted"
    SYNTHETIC_OK = "SyntheticOk"


class Dimension(StrEnum):
    """The only dimension names a metric may carry (04 §2.3); there is no ``env`` one (O-4)."""

    PURPOSE = "Purpose"
    REASON = "Reason"
    OUTCOME = "Outcome"
    KEY = "Key"
    ROUTE_CLASS = "RouteClass"
    KIND = "Kind"
    STATUS = "Status"
    JOB = "Job"


ALLOWED_DIMENSIONS: Mapping[Metric, frozenset[Dimension]] = {
    Metric.PAYMENT_SUCCEEDED: frozenset({Dimension.PURPOSE}),
    Metric.PAYMENT_FAILED: frozenset({Dimension.REASON}),
    Metric.STRIPE_EVENT_OUTCOME: frozenset({Dimension.OUTCOME}),
    Metric.STRIPE_EVENT_INGEST_LAG: frozenset(),
    Metric.STRIPE_EVENT_PROCESS_LAG: frozenset(),
    Metric.STRIPE_API_LATENCY: frozenset({Dimension.KEY}),
    Metric.API_LATENCY: frozenset({Dimension.ROUTE_CLASS}),
    Metric.STRIPE_API_ERROR: frozenset({Dimension.KEY}),
    Metric.STRIPE_PERMISSION_ERROR: frozenset({Dimension.KEY}),
    Metric.DESTINATION_ENABLED: frozenset(),
    Metric.OUTBOX_PENDING: frozenset(),
    Metric.OUTBOX_OLDEST_AGE_SECONDS: frozenset(),
    Metric.OUTBOX_DEAD: frozenset(),
    Metric.RECONCILIATION_MISMATCH: frozenset({Dimension.KIND}),
    Metric.NOTIFICATION_OUTCOME: frozenset({Dimension.STATUS}),
    Metric.JOB_COMPLETED: frozenset({Dimension.JOB}),
    Metric.SYNTHETIC_OK: frozenset(),
}


def check_dimensions(metric: Metric, dimensions: Mapping[Dimension, str]) -> None:
    """Raise ``ValueError`` if ``dimensions`` is not exactly what 04 §2.3 allows for ``metric``."""
    allowed = ALLOWED_DIMENSIONS[metric]
    unexpected = set(dimensions) - allowed
    missing = allowed - set(dimensions)
    if unexpected or missing:
        raise ValueError(
            f"{metric.value}: dimensions must be {sorted(allowed)}, "
            f"got unexpected={sorted(unexpected)} missing={sorted(missing)}"
        )

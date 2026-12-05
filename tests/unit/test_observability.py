"""Observability skeleton: redaction formatter, metric allow-list, correlation context (M0.3)."""

import io
import json
import re
import uuid

import pytest
from app.observability.context import correlation_scope, get_correlation_id, is_uuid
from app.observability.logging import REDACTED, RedactingFormatter, get_logger, redact
from app.observability.metrics import ALLOWED_DIMENSIONS, Dimension, Metric, check_dimensions
from aws_lambda_powertools import Logger

from tests.oracles.catalogue import REPO_ROOT


def stripe_key() -> str:
    return "sk_" + "test_aB3dE5fG7hJ9kL1m"


def test_redact_replaces_never_logged_keys_at_any_depth() -> None:
    cleaned = redact(
        {"email": "a@b.ca", "ok": 1, "nested": {"Authorization": "x", "items": [{"dob": "2020"}]}}
    )
    assert cleaned == {
        "email": REDACTED,
        "ok": 1,
        "nested": {"Authorization": REDACTED, "items": [{"dob": REDACTED}]},
    }


def test_redact_catches_keys_that_contain_a_sensitive_word() -> None:
    """The review finding: exact names missed `parent_email`, `child_first_name`, `X-Api-Key`."""
    sensitive = {
        "parent_email": "a@b.ca",
        "guardian_phone": "902",
        "child_first_name": "Amina",
        "child_last_name": "Khan",
        "billing_address": "1 Main St",
        "date_of_birth": "2018-01-01",
        "medical_notes": "asthma",
        "aid_document_name": "pay-stub.pdf",
        "X-Api-Key": "k",
        "Stripe-Signature": "t=1,v1=x",
        "request_body": "{}",
        "refresh_token": "t",
        "client_secret": "s",
    }
    assert redact(sensitive) == dict.fromkeys(sensitive, REDACTED)


def test_redact_keeps_every_field_that_04_section_2_2_allows() -> None:
    """The doc is the oracle (07 T-4): the allowed fields of the table must not be redacted."""
    text = (REPO_ROOT / "docs/proposed/04-notifications-observability.md").read_text()
    section = text.split("### 2.2 Log fields and PII rules")[1].split("### 2.3")[0]
    allowed: set[str] = set()
    for first, second in re.findall(r"^\| ([^|]+) \| ([^|]+) \| [^|]+ \|$", section, re.MULTILINE):
        if first.strip().startswith(("Field", "**Never")):
            continue
        for code in re.findall(r"`([^`]+)`", first + " " + second):
            allowed.update(
                re.findall(r"\b[a-z][a-z_]*\b", code.split("…")[0]) if "," in code else []
            )
            if re.fullmatch(r"[a-z_]+", code):
                allowed.add(code)
    assert {"function_name", "stripe_key", "stripe_account_id", "outbox_id", "route"} <= allowed
    assert [key for key in sorted(allowed) if redact({key: "x"})[key] == REDACTED] == []


def test_redact_masks_an_email_address_inside_text() -> None:
    cleaned = redact("send failed for parent.name+tag@example.co.uk after retry")
    assert cleaned == f"send failed for {REDACTED} after retry"


def test_redact_masks_stripe_secret_shapes_inside_text() -> None:
    cleaned = redact(f"call failed with key {stripe_key()} at /v1/x")
    assert stripe_key() not in cleaned
    assert cleaned == f"call failed with key {REDACTED} at /v1/x"


def test_redact_leaves_other_values_alone() -> None:
    assert redact({"count": 3, "ratio": 0.5, "flag": True, "none": None, "raw": b"xx"}) == {
        "count": 3,
        "ratio": 0.5,
        "flag": True,
        "none": None,
        "raw": b"xx",
    }


def test_formatter_redacts_keys_added_with_append_keys_and_tracebacks() -> None:
    """A logging filter cannot see these; the formatter can (06 §2.7)."""
    stream = io.StringIO()
    logger = Logger(
        service=f"redaction-{uuid.uuid4().hex}",
        logger_formatter=RedactingFormatter(),
        stream=stream,
    )
    logger.append_keys(first_name="Amina")
    try:
        raise RuntimeError(f"boom {stripe_key()}")
    except RuntimeError:
        logger.exception("payment failed", email="parent@example.ca", route="/v1/x")

    line = json.loads(stream.getvalue().splitlines()[-1])
    assert line["first_name"] == REDACTED
    assert line["email"] == REDACTED
    assert line["route"] == "/v1/x"
    assert stripe_key() not in stream.getvalue()
    assert "parent@example.ca" not in stream.getvalue()


def test_get_logger_uses_the_redacting_formatter() -> None:
    logger = get_logger(f"get-logger-{uuid.uuid4().hex}")
    assert isinstance(logger.registered_formatter, RedactingFormatter)


def test_every_metric_has_an_entry_in_the_dimension_table() -> None:
    assert set(ALLOWED_DIMENSIONS) == set(Metric)


def test_metric_names_equal_the_custom_series_of_04_section_2_3() -> None:
    """The doc is the oracle (07 T-4): the enum cannot drift from the 04 §2.3 table."""
    text = (REPO_ROOT / "docs/proposed/04-notifications-observability.md").read_text()
    section = text.split("### 2.3 Metrics")[1].split("### 2.4")[0]
    documented: set[str] = set()
    for row in re.findall(r"^\| ([^|]+) \| (?:Counter|Gauge|Timer)", section, re.MULTILINE):
        documented.update(name.strip() for name in row.split(","))
    assert documented == {metric.value for metric in Metric}


def test_check_dimensions_accepts_exactly_the_allowed_set() -> None:
    check_dimensions(Metric.PAYMENT_FAILED, {Dimension.REASON: "card_declined"})
    check_dimensions(Metric.OUTBOX_DEAD, {})


@pytest.mark.parametrize(
    ("metric", "dimensions"),
    [
        (Metric.PAYMENT_FAILED, {}),
        (Metric.PAYMENT_FAILED, {Dimension.REASON: "x", Dimension.KEY: "api"}),
        (Metric.OUTBOX_DEAD, {Dimension.JOB: "x"}),
    ],
)
def test_check_dimensions_rejects_missing_and_unexpected(
    metric: Metric, dimensions: dict[Dimension, str]
) -> None:
    with pytest.raises(ValueError, match=metric.value):
        check_dimensions(metric, dimensions)


def test_correlation_scope_sets_and_restores() -> None:
    assert get_correlation_id() is None
    with correlation_scope("abc"):
        assert get_correlation_id() == "abc"
        with correlation_scope("inner"):
            assert get_correlation_id() == "inner"
        assert get_correlation_id() == "abc"
    assert get_correlation_id() is None


def test_correlation_scope_restores_after_an_error() -> None:
    with pytest.raises(RuntimeError), correlation_scope("abc"):
        raise RuntimeError
    assert get_correlation_id() is None


def test_is_uuid_accepts_only_the_canonical_form() -> None:
    canonical = str(uuid.uuid4())
    assert is_uuid(canonical)
    assert is_uuid(canonical.upper())
    assert not is_uuid("not-a-uuid")
    assert not is_uuid("")
    # uuid.UUID() alone would accept each of these (the review finding).
    assert not is_uuid(canonical.replace("-", ""))
    assert not is_uuid("{" + canonical + "}")
    assert not is_uuid("urn:uuid:" + canonical)

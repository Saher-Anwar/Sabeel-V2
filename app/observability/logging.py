"""Powertools JSON logger with redaction in a custom formatter (06 §2.7, 04 §2.2).

A logging filter cannot see keys added with ``append_keys`` or formatted tracebacks, so the
redaction runs in the formatter, on the finished log dict, just before serialisation.

Stub: the key list and the secret pattern below cover 04 §2.2's "never logged" row. The canary test
that proves no PII reaches a log (T-NFR-07) arrives with M14.
"""

import json
from collections.abc import Mapping, Sequence
from typing import Any

from aws_lambda_powertools import Logger
from aws_lambda_powertools.logging.formatter import LambdaPowertoolsFormatter

from app.settings import SECRET_SHAPE

REDACTED = "[REDACTED]"

# Compared in lower case. 04 §2.2: email, phone, names, date of birth, medical notes, addresses,
# aid document names, bodies, Authorization and Stripe-Signature headers, secrets, card data.
NEVER_LOGGED_KEYS = frozenset(
    {
        "email",
        "phone",
        "phone_number",
        "first_name",
        "last_name",
        "full_name",
        "date_of_birth",
        "dob",
        "medical_notes",
        "address",
        "street",
        "postal_code",
        "aid_document_name",
        "body",
        "request_body",
        "response_body",
        "authorization",
        "stripe-signature",
        "stripe_signature",
        "password",
        "secret",
        "client_secret",
        "api_key",
        "stripe_key_value",
        "card_number",
        "pan",
        "cvc",
    }
)


def redact(value: Any) -> Any:
    """Return ``value`` with never-logged keys replaced and Stripe-secret shapes masked."""
    if isinstance(value, Mapping):
        return {
            key: REDACTED if str(key).lower() in NEVER_LOGGED_KEYS else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, str):
        return SECRET_SHAPE.sub(REDACTED, value)
    if isinstance(value, Sequence) and not isinstance(value, bytes | bytearray):
        return [redact(item) for item in value]
    return value


class RedactingFormatter(LambdaPowertoolsFormatter):
    """Powertools formatter that redacts the log dict before it is serialised to JSON."""

    def serialize(self, log: Any) -> str:
        # Powertools stringifies objects it cannot encode (an exception in the stack trace, a
        # Decimal, ...) only while dumping. Dump once with its own rules so redaction sees the
        # final text, then dump the redacted copy.
        plain = json.loads(super().serialize(log))
        return super().serialize(redact(plain))


def get_logger(service: str = "sabeel") -> Logger:
    """A Powertools logger that uses :class:`RedactingFormatter`."""
    return Logger(service=service, logger_formatter=RedactingFormatter())

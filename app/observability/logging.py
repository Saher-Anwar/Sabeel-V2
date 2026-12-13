"""Powertools JSON logger with redaction in a custom formatter (06 §2.7, 04 §2.2).

A logging filter cannot see keys added with ``append_keys`` or formatted tracebacks, so the
redaction runs in the formatter, on the finished log dict, just before serialisation.

The key rules and the secret, e-mail and card-number patterns cover 04 §2.2's "never logged" row
as far as a formatter can; T-NFR-07 proves it with canary PII. ``LOGGER`` is the process logger:
its keys are cleared at the start of every invocation (06 §2.7).
"""

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from aws_lambda_powertools import Logger
from aws_lambda_powertools.logging.formatter import LambdaPowertoolsFormatter

from app.settings import SECRET_SHAPE

REDACTED = "[REDACTED]"

# 04 §2.2, "never logged": email, phone, names, date of birth, medical notes, addresses, aid
# document names, bodies, Authorization and Stripe-Signature headers, any secret or key, card data.
# A key is redacted when its normalised form (lower case, "-" as "_") is one of the exact names, or
# contains one of the fragments, so `parent_email`, `child_first_name` and `X-Api-Key` are caught
# as well as `email`. The fields 04 §2.2 allows (function_name, stripe_key, stripe_account_id, ...)
# contain no fragment; a test keeps it that way.
NEVER_LOGGED_KEYS = frozenset({"body", "pan", "cvc", "dob", "street", "surname"})
SENSITIVE_KEY_FRAGMENTS = (
    "email",
    "phone",
    "first_name",
    "last_name",
    "full_name",
    "date_of_birth",
    "birth_date",
    "medical",
    "address",
    "postal",
    "aid_document",
    "_body",
    "authorization",
    "signature",
    "password",
    "secret",
    "token",
    "api_key",
    "apikey",
    "card_number",
)

# An e-mail address inside free text (a message, a traceback). Phone numbers and names cannot be
# recognised in text without false positives; those stay a matter of never passing them to the
# logger.
EMAIL_SHAPE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

# 13 to 19 digits, optionally grouped by spaces or hyphens; masked only when the Luhn check passes,
# so ids and timestamps that happen to be long numbers stay readable.
CARD_SHAPE = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)")


def luhn_valid(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char)
        if index % 2:
            value = value * 2 - 9 if value > 4 else value * 2
        total += value
    return total % 10 == 0


def _mask_card(match: re.Match[str]) -> str:
    digits = re.sub(r"[ -]", "", match.group())
    return REDACTED if luhn_valid(digits) else match.group()


def is_sensitive_key(key: object) -> bool:
    """True when the value under ``key`` must never be logged."""
    name = str(key).lower().replace("-", "_")
    return name in NEVER_LOGGED_KEYS or any(
        fragment in name for fragment in SENSITIVE_KEY_FRAGMENTS
    )


def redact(value: Any) -> Any:
    """Return ``value`` with sensitive keys replaced and secret and e-mail shapes masked in text."""
    if isinstance(value, Mapping):
        return {
            key: REDACTED if is_sensitive_key(key) else redact(item) for key, item in value.items()
        }
    if isinstance(value, str):
        masked = EMAIL_SHAPE.sub(REDACTED, SECRET_SHAPE.sub(REDACTED, value))
        return CARD_SHAPE.sub(_mask_card, masked)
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


LOGGER = get_logger()
"""The one logger of the process; ``RequestContext`` and the handlers add keys to it."""

"""``FakeMailer``: stand-in for the ``Mailer`` port; records what would be sent (07 §1)."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class SentEmail:
    to: str
    template: str
    locale: str
    data: dict[str, Any] = field(default_factory=dict)


class FakeMailer:
    def __init__(self) -> None:
        self.sent: list[SentEmail] = []

    def send(self, to: str, template: str, locale: str, data: dict[str, Any] | None = None) -> None:
        self.sent.append(SentEmail(to, template, locale, dict(data or {})))

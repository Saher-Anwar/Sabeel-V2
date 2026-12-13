"""Protocols for every external system and for time and ids (06 §1, §2.1).

M3 adds ``Clock``. StripeGateway, QueuePublisher, Mailer, BlobStore, SecretProvider and BotCheck
come with their milestones.
"""

from datetime import datetime
from typing import Protocol


class Clock(Protocol):
    """The current time, timezone-aware UTC. Services never call ``datetime.now()``."""

    def now(self) -> datetime: ...

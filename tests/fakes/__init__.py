"""Fakes that plug into the ports (07 §2).

Present: ``FrozenClock``, ``InMemoryQueue``, ``FakeMailer`` (stubs). To come:
``FakeStripeTransport`` (M7, plugs into the gateway's ``http_client``) and ``ApiGatewayScope`` (M3).
"""

from tests.fakes.clock import FrozenClock
from tests.fakes.mailer import FakeMailer, SentEmail
from tests.fakes.queue import InMemoryQueue, QueueMessage

__all__ = ["FakeMailer", "FrozenClock", "InMemoryQueue", "QueueMessage", "SentEmail"]

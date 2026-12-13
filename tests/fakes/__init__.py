"""Fakes that plug into the ports (07 §2).

Present: ``FrozenClock``, ``InMemoryQueue``, ``FakeMailer`` (stubs), ``ApiGatewayScope``. To come:
``FakeStripeTransport`` (M7, plugs into the gateway's ``http_client``).
"""

from tests.fakes.api_gateway import ApiGatewayScope
from tests.fakes.clock import FrozenClock
from tests.fakes.mailer import FakeMailer, SentEmail
from tests.fakes.queue import InMemoryQueue, QueueMessage

__all__ = [
    "ApiGatewayScope",
    "FakeMailer",
    "FrozenClock",
    "InMemoryQueue",
    "QueueMessage",
    "SentEmail",
]

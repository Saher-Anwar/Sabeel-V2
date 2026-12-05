"""``InMemoryQueue``: stand-in for the ``QueuePublisher`` port and SQS (07 §1).

Stub: records published messages per queue and applies the FIFO rules the design relies on
(``.fifo`` queues need a group id and a deduplication id; a repeated deduplication id is dropped).
Delivery, visibility timeouts and redrive arrive with the async backbone (M4).
"""

import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class QueueMessage:
    queue: str
    body: str
    message_id: str
    group_id: str | None = None
    dedup_id: str | None = None


class InMemoryQueue:
    def __init__(self) -> None:
        self._messages: dict[str, list[QueueMessage]] = {}

    def publish(
        self,
        queue: str,
        body: str,
        *,
        group_id: str | None = None,
        dedup_id: str | None = None,
    ) -> QueueMessage:
        """Append a message; on a FIFO queue a repeated ``dedup_id`` returns the first message."""
        existing = self._messages.setdefault(queue, [])
        if queue.endswith(".fifo"):
            if group_id is None or dedup_id is None:
                raise ValueError(f"{queue} is FIFO: group_id and dedup_id are required")
            for message in existing:
                if message.dedup_id == dedup_id:
                    return message
        message = QueueMessage(queue, body, uuid.uuid4().hex, group_id, dedup_id)
        existing.append(message)
        return message

    def pending(self, queue: str) -> list[QueueMessage]:
        return list(self._messages.get(queue, []))

    def drain(self, queue: str) -> list[QueueMessage]:
        """Return every pending message of ``queue`` in order and empty it."""
        return self._messages.pop(queue, [])

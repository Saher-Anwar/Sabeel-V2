"""Local worker process for the compose stack (06 §4).

The database-polling queue consumer (``adapters/local``, ``FOR UPDATE SKIP LOCKED`` over the outbox,
``stripe_event`` and ``notification`` tables) arrives with the async backbone (M4). Until then this
process only stays up and logs that it is idle, so ``docker compose up`` shows the intended shape.
"""

import signal
import threading
from types import FrameType

from app.observability.logging import get_logger

logger = get_logger("sabeel-dev-worker")


def main() -> int:
    stop = threading.Event()

    def _stop(signum: int, frame: FrameType | None) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    logger.info("dev worker is idle: queue polling is not implemented yet (M4)")
    stop.wait()
    logger.info("dev worker stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

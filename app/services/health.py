"""``GET /v1/health``: the process answers and the database answers ``SELECT 1`` (02 §3.1)."""

from app.db.uow import UnitOfWork
from app.domain.errors import DatabaseUnavailable
from app.repositories import health


class HealthService:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    def database_ok(self) -> bool:
        try:
            with self._uow.read() as tx:
                return health.ping(tx.session)
        except DatabaseUnavailable:
            return False

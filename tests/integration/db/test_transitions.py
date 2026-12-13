"""Status-guarded transitions (05 §6, ADR-11, T-SM-04) and the optimistic ``version`` lock."""

import threading
import time
import uuid

import psycopg
import pytest
from app.db.models import MembershipApplication, Notification
from app.db.session import session_factory
from app.db.uow import UnitOfWork
from app.domain.enums import MembershipApplicationStatus as Status
from app.domain.enums import NotificationStatus
from app.repositories.transitions import transition
from sqlalchemy import select
from sqlalchemy.orm.exc import StaleDataError

from tests.conftest import Database
from tests.factories import make_membership_application, make_user
from tests.integration.db.conftest import EngineAs


def _application(uow: UnitOfWork) -> uuid.UUID:
    with uow.transaction() as tx:
        return make_membership_application(tx.session, make_user(tx.session)).id


def _state(uow: UnitOfWork, row_id: uuid.UUID) -> tuple[Status, int]:
    with uow.read() as tx:
        row = tx.session.get_one(MembershipApplication, row_id)
        return row.status, row.version


def _wait_until_blocked(database: Database, role: str) -> None:
    """Until ``role`` waits on a row lock in this database (5 s at most)."""
    deadline = time.monotonic() + 5
    with psycopg.connect(database.dsn, autocommit=True) as admin:
        while time.monotonic() < deadline:
            row = admin.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE datname = %s AND usename = %s "
                "AND wait_event_type = 'Lock'",
                (database.name, role),
            ).fetchone()
            if row and row[0]:
                return
            time.sleep(0.02)
    raise AssertionError(f"{role} never waited on the lock")


@pytest.mark.tid("T-SM-04")
def test_t_sm_04_a_stale_writer_updates_no_row_under_concurrent_writers(
    database: Database, engine_as: EngineAs, api: UnitOfWork
) -> None:
    row_id = _application(api)
    approver = UnitOfWork(session_factory(engine_as("app_api")))
    rejecter = UnitOfWork(session_factory(engine_as("app_worker")))
    first_wrote = threading.Event()
    results: dict[str, bool] = {}

    def approve() -> None:
        with approver.transaction() as tx:
            results["approve"] = transition(
                tx.session, MembershipApplication, row_id,
                expected=Status.SUBMITTED, new=Status.PENDING_PAYMENT,
            )  # fmt: skip
            first_wrote.set()
            _wait_until_blocked(database, "app_worker")  # commit only once the rival waits

    def reject() -> None:
        first_wrote.wait(5)
        with rejecter.transaction() as tx:
            results["reject"] = transition(
                tx.session, MembershipApplication, row_id,
                expected=Status.SUBMITTED, new=Status.REJECTED,
            )  # fmt: skip

    threads = [threading.Thread(target=approve), threading.Thread(target=reject)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert results == {"approve": True, "reject": False}
    assert _state(api, row_id) == (Status.PENDING_PAYMENT, 1)


@pytest.mark.tid("T-SM-04")
def test_t_sm_04_a_transition_from_the_wrong_state_changes_nothing(api: UnitOfWork) -> None:
    row_id = _application(api)
    with api.transaction() as tx:
        assert not transition(
            tx.session, MembershipApplication, row_id,
            expected=Status.PENDING_PAYMENT, new=Status.ACTIVE,
        )  # fmt: skip
        assert transition(
            tx.session, MembershipApplication, row_id,
            expected={Status.SUBMITTED, Status.PENDING_PAYMENT}, new=Status.WITHDRAWN,
        )  # fmt: skip
    assert _state(api, row_id) == (Status.WITHDRAWN, 1)


def test_an_orm_edit_of_a_stale_version_raises(api: UnitOfWork, engine_as: EngineAs) -> None:
    """05 §6: PATCH with If-Match is an ORM update guarded by ``version`` (412 on mismatch)."""
    row_id = _application(api)
    other = UnitOfWork(session_factory(engine_as("app_api")))

    def edit_elsewhere() -> None:  # another request, on its own thread, commits first
        with other.transaction() as other_tx:
            other_tx.session.get_one(MembershipApplication, row_id).decision_reason = "theirs"

    def edit_here() -> None:  # read, lose the race, then write
        with api.transaction() as tx:
            mine = tx.session.get_one(MembershipApplication, row_id)
            thread = threading.Thread(target=edit_elsewhere)
            thread.start()
            thread.join(5)
            mine.decision_reason = "mine"

    with pytest.raises(StaleDataError):
        edit_here()
    assert _state(api, row_id) == (Status.SUBMITTED, 1)


def test_updated_at_moves_on_update_and_is_read_back(api: UnitOfWork) -> None:
    row_id = _application(api)
    with api.read() as tx:
        before = tx.session.scalar(
            select(MembershipApplication.updated_at).where(MembershipApplication.id == row_id)
        )
    with api.transaction() as tx:
        row = tx.session.get_one(MembershipApplication, row_id)
        row.decision_reason = "edited"
        tx.session.flush()
        after = row.updated_at  # FetchedValue: loaded after the trigger ran
    assert before is not None
    assert after > before


def test_updated_at_is_readable_after_the_unit_of_work_closes(api: UnitOfWork) -> None:
    """A service returns the row it changed: ``updated_at`` comes back with RETURNING."""
    row_id = _application(api)
    with api.transaction() as tx:
        row = tx.session.get_one(MembershipApplication, row_id)
        created = row.updated_at
        row.decision_reason = "edited"
    assert row.updated_at > created  # no DetachedInstanceError: nothing left to load


def test_an_orm_edit_after_a_transition_in_the_same_transaction(api: UnitOfWork) -> None:
    """The service records a reason after the guarded transition: one transaction, no stale row."""
    row_id = _application(api)
    with api.transaction() as tx:
        row = tx.session.get_one(MembershipApplication, row_id)
        assert transition(
            tx.session, MembershipApplication, row_id,
            expected=Status.SUBMITTED, new=Status.REJECTED,
        )  # fmt: skip
        assert (row.status, row.version) == (Status.REJECTED, 1)  # the loaded row is in sync
        row.decision_reason = "incomplete"
    assert _state(api, row_id) == (Status.REJECTED, 2)


def test_a_transition_on_a_table_without_version(api: UnitOfWork) -> None:
    """Some status tables have no ``version`` (the outbox, notifications, events): status only."""
    with api.transaction() as tx:
        email = Notification(
            template="test",
            template_version=1,
            recipient_email="a@example.org",
            entity_type="test",
            entity_id=uuid.uuid7(),
            dedupe_key="test:1",
        )
        tx.session.add(email)
        tx.session.flush()
        assert transition(
            tx.session, Notification, email.id,
            expected=NotificationStatus.QUEUED, new=NotificationStatus.SENDING,
        )  # fmt: skip
        assert email.status == NotificationStatus.SENDING

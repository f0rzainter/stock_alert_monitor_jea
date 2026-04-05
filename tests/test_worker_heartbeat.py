from datetime import datetime, timezone

from sqlalchemy import delete

from app.models import WorkerHeartbeat
from app.services.worker_heartbeat import get_heartbeat, record_successful_cycle


def test_record_successful_cycle_upserts(db_session) -> None:
    t1 = datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc)
    record_successful_cycle(db_session, t1)
    row = get_heartbeat(db_session)
    assert row is not None
    assert row.id == 1
    la = row.last_successful_cycle_at
    if la and la.tzinfo is None:
        la = la.replace(tzinfo=timezone.utc)
    assert la == t1

    t2 = datetime(2026, 1, 1, 11, 0, tzinfo=timezone.utc)
    record_successful_cycle(db_session, t2)
    db_session.expire_all()
    row2 = get_heartbeat(db_session)
    assert row2 is not None
    lb = row2.last_successful_cycle_at
    if lb and lb.tzinfo is None:
        lb = lb.replace(tzinfo=timezone.utc)
    assert lb == t2


def test_get_heartbeat_missing_row(db_session) -> None:
    db_session.execute(delete(WorkerHeartbeat))
    db_session.commit()
    assert get_heartbeat(db_session) is None

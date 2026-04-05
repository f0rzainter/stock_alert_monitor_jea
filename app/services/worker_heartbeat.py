from datetime import datetime

from sqlalchemy.orm import Session

from app.models import WorkerHeartbeat

ROW_ID = 1


def record_successful_cycle(db: Session, at: datetime) -> None:
    row = db.get(WorkerHeartbeat, ROW_ID)
    if row is None:
        row = WorkerHeartbeat(id=ROW_ID, last_successful_cycle_at=at)
        db.add(row)
    else:
        row.last_successful_cycle_at = at
    db.commit()


def get_heartbeat(db: Session) -> WorkerHeartbeat | None:
    return db.get(WorkerHeartbeat, ROW_ID)

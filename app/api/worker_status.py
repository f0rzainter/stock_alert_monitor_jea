from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.schemas import WorkerStatusRead
from app.services.market_session import should_run_monitor
from app.services.ops_status import is_worker_stale, stale_threshold_seconds
from app.services.worker_heartbeat import get_heartbeat

router = APIRouter(prefix="/worker", tags=["worker"])


@router.get("/status", response_model=WorkerStatusRead)
def worker_status(db: Session = Depends(get_db)) -> WorkerStatusRead:
    settings = get_settings()
    row = get_heartbeat(db)
    last = row.last_successful_cycle_at if row else None
    now = datetime.now(timezone.utc)
    threshold = stale_threshold_seconds(
        settings.monitor_interval_seconds,
        settings.worker_stale_seconds,
    )
    return WorkerStatusRead(
        last_successful_cycle_at=last,
        monitor_interval_seconds=settings.monitor_interval_seconds,
        market_session_mode=settings.market_session_mode,
        within_market_session=should_run_monitor(now, settings.market_session_mode),
        stale=is_worker_stale(last, now, threshold),
        stale_threshold_seconds=threshold,
    )

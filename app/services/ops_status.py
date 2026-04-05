from datetime import datetime, timezone


def stale_threshold_seconds(
    monitor_interval_seconds: int,
    worker_stale_seconds: int | None,
) -> int:
    if worker_stale_seconds is not None:
        return worker_stale_seconds
    return monitor_interval_seconds * 2


def is_worker_stale(
    last_success_at: datetime | None,
    now: datetime,
    stale_after_seconds: int,
) -> bool:
    if last_success_at is None:
        return True
    last = last_success_at
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    now_aware = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    delta = now_aware.astimezone(timezone.utc) - last.astimezone(timezone.utc)
    return delta.total_seconds() > stale_after_seconds

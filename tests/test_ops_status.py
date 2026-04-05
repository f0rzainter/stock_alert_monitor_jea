from datetime import datetime, timedelta, timezone

from app.services.ops_status import is_worker_stale, stale_threshold_seconds


def test_stale_threshold_default_is_twice_interval() -> None:
    assert stale_threshold_seconds(60, None) == 120
    assert stale_threshold_seconds(60, 90) == 90


def test_stale_when_never_heartbeat() -> None:
    now = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    assert is_worker_stale(None, now, 120) is True


def test_not_stale_when_recent_heartbeat() -> None:
    now = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    last = now - timedelta(seconds=30)
    assert is_worker_stale(last, now, 120) is False


def test_stale_when_heartbeat_too_old() -> None:
    now = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    last = now - timedelta(seconds=200)
    assert is_worker_stale(last, now, 120) is True


def test_naive_last_heartbeat_treated_as_utc() -> None:
    now = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    last_naive = datetime(2026, 1, 1, 11, 59, 0)
    assert is_worker_stale(last_naive, now, 120) is False

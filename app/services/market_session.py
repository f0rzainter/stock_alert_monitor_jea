"""
US cash-equity session windows in America/New_York.

- Premarket:  04:00–09:30
- Regular:    09:30–16:00
- After hours: 16:00–20:00

Weekends never count as in-session unless mode is always_on.
"""

from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

from app.market_config import MarketSessionMode

US_EASTERN = ZoneInfo("America/New_York")


def _bounds_for_eastern_date(eastern: datetime) -> tuple[datetime, datetime, datetime, datetime]:
    d = eastern.date()
    tz = eastern.tzinfo
    pre_open = datetime.combine(d, time(4, 0), tzinfo=tz)
    reg_open = datetime.combine(d, time(9, 30), tzinfo=tz)
    reg_close = datetime.combine(d, time(16, 0), tzinfo=tz)
    after_close = datetime.combine(d, time(20, 0), tzinfo=tz)
    return pre_open, reg_open, reg_close, after_close


def should_run_monitor(now_utc: datetime, mode: MarketSessionMode) -> bool:
    """Return True if the worker should run price checks at this instant."""
    if mode == MarketSessionMode.always_on:
        return True
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    eastern = now_utc.astimezone(US_EASTERN)
    if eastern.weekday() >= 5:
        return False

    pre_open, reg_open, reg_close, after_close = _bounds_for_eastern_date(eastern)

    if mode == MarketSessionMode.regular_only:
        return reg_open <= eastern < reg_close
    if mode == MarketSessionMode.include_premarket:
        return pre_open <= eastern < reg_close
    if mode == MarketSessionMode.include_afterhours:
        return reg_open <= eastern < after_close
    return False


def session_label_for_quote_instant(instant_utc: datetime) -> str:
    """
    Bucket a quote timestamp into a coarse US-session label (for metadata/logging).
    """
    if instant_utc.tzinfo is None:
        instant_utc = instant_utc.replace(tzinfo=timezone.utc)
    eastern = instant_utc.astimezone(US_EASTERN)
    if eastern.weekday() >= 5:
        return "closed_weekend"

    pre_open, reg_open, reg_close, after_close = _bounds_for_eastern_date(eastern)
    if eastern < pre_open or eastern >= after_close:
        return "closed"
    if pre_open <= eastern < reg_open:
        return "premarket"
    if reg_open <= eastern < reg_close:
        return "regular"
    if reg_close <= eastern < after_close:
        return "afterhours"
    return "unknown"

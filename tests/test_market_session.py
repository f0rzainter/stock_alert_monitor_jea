from datetime import datetime, timezone

import pytest

from app.market_config import MarketSessionMode
from app.services.market_session import session_label_for_quote_instant, should_run_monitor


def test_session_label_weekday_regular_hours() -> None:
    # Monday 2026-03-02 15:00 UTC = 10:00 US/Eastern (EST): regular
    dt = datetime(2026, 3, 2, 15, 0, tzinfo=timezone.utc)
    assert session_label_for_quote_instant(dt) == "regular"


def test_always_on_allows_weekend() -> None:
    saturday = datetime(2026, 3, 7, 15, 0, tzinfo=timezone.utc)
    assert should_run_monitor(saturday, MarketSessionMode.always_on) is True


@pytest.mark.parametrize(
    ("utc_dt", "mode", "expected"),
    [
        # Monday 2026-03-02 14:30 UTC = 09:30 US/Eastern (EST): regular open
        (
            datetime(2026, 3, 2, 14, 30, tzinfo=timezone.utc),
            MarketSessionMode.regular_only,
            True,
        ),
        # Same moment, include_premarket (premarket + regular window ends 16:00 ET)
        (
            datetime(2026, 3, 2, 14, 30, tzinfo=timezone.utc),
            MarketSessionMode.include_premarket,
            True,
        ),
        # Monday 08:00 US/Eastern => 13:00 UTC (EST): premarket only
        (
            datetime(2026, 3, 2, 13, 0, tzinfo=timezone.utc),
            MarketSessionMode.regular_only,
            False,
        ),
        (
            datetime(2026, 3, 2, 13, 0, tzinfo=timezone.utc),
            MarketSessionMode.include_premarket,
            True,
        ),
        # Monday 17:00 US/Eastern => 22:00 UTC (EST): after hours
        (
            datetime(2026, 3, 2, 22, 0, tzinfo=timezone.utc),
            MarketSessionMode.regular_only,
            False,
        ),
        (
            datetime(2026, 3, 2, 22, 0, tzinfo=timezone.utc),
            MarketSessionMode.include_afterhours,
            True,
        ),
        # include_premarket ends at 16:00 ET, so 17:00 ET is outside
        (
            datetime(2026, 3, 2, 22, 0, tzinfo=timezone.utc),
            MarketSessionMode.include_premarket,
            False,
        ),
        # Saturday (markets closed for non-always modes)
        (
            datetime(2026, 3, 7, 15, 0, tzinfo=timezone.utc),
            MarketSessionMode.regular_only,
            False,
        ),
    ],
)
def test_session_windows(utc_dt: datetime, mode: MarketSessionMode, expected: bool) -> None:
    assert should_run_monitor(utc_dt, mode) is expected

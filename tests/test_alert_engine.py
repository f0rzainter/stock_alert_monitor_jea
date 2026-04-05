from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models import AlertHistory, AlertRule
from app.services.alert_engine import (
    build_alert_message,
    fetch_quotes_for_symbols,
    format_telegram_alert,
    is_cooldown_active,
    is_quote_stale,
    process_rule,
    run_monitor_cycle,
    should_trigger_alert,
)
from app.services.price_service import MockPriceProvider
from app.services.quote import Quote


class FakeTelegram:
    def __init__(self) -> None:
        self.messages: list[str] = []

    @property
    def configured(self) -> bool:
        return True

    def send_message(self, text: str) -> bool:
        self.messages.append(text)
        return True


def _rule(**kwargs):
    r = SimpleNamespace(
        id=1,
        symbol="AAPL",
        threshold_price=Decimal("100"),
        active=True,
        cooldown_minutes=60,
        last_alert_at=None,
    )
    for k, v in kwargs.items():
        setattr(r, k, v)
    return r


def _q(
    symbol: str = "AAPL",
    price: Decimal = Decimal("100"),
    *,
    quote_time: datetime | None = None,
    source: str = "mock",
    session: str | None = "regular",
    delayed: bool | None = False,
) -> Quote:
    return Quote(
        symbol=symbol,
        price=price,
        quote_time=quote_time,
        source=source,
        market_session=session,
        is_delayed=delayed,
    )


def test_should_trigger_when_price_at_or_below_threshold() -> None:
    now = datetime.now(timezone.utc)
    rule = _rule(threshold_price=Decimal("100"))
    assert should_trigger_alert(rule, Decimal("100"), now) is True
    assert should_trigger_alert(rule, Decimal("99.99"), now) is True


def test_should_not_trigger_when_price_above_threshold() -> None:
    now = datetime.now(timezone.utc)
    rule = _rule(threshold_price=Decimal("100"))
    assert should_trigger_alert(rule, Decimal("100.01"), now) is False


def test_should_not_trigger_when_rule_inactive() -> None:
    now = datetime.now(timezone.utc)
    rule = _rule(active=False)
    assert should_trigger_alert(rule, Decimal("50"), now) is False


def test_cooldown_blocks_repeat_until_window_passes() -> None:
    base = datetime(2026, 3, 1, 12, 0, tzinfo=timezone.utc)
    rule = _rule(cooldown_minutes=60, last_alert_at=base)
    assert is_cooldown_active(rule, base + timedelta(minutes=30)) is True
    assert should_trigger_alert(rule, Decimal("50"), base + timedelta(minutes=30)) is False
    assert is_cooldown_active(rule, base + timedelta(minutes=60)) is False
    assert should_trigger_alert(rule, Decimal("50"), base + timedelta(minutes=60)) is True


def test_cooldown_minutes_zero_allows_immediate_repeat() -> None:
    base = datetime(2026, 3, 1, 12, 0, tzinfo=timezone.utc)
    rule = _rule(cooldown_minutes=0, last_alert_at=base)
    assert is_cooldown_active(rule, base) is False


def test_build_alert_message_includes_symbol_and_prices() -> None:
    rule = _rule(symbol="MSFT", threshold_price=Decimal("300"))
    q = _q(symbol="MSFT", price=Decimal("299"), quote_time=datetime(2026, 1, 1, tzinfo=timezone.utc))
    msg = build_alert_message(rule, q)
    assert "Stock Alert" in msg
    assert "MSFT" in msg
    assert "$299.00" in msg
    assert "$300.00" in msg
    assert "mock" in msg
    assert "Session: Regular session" in msg
    assert "Data: Real-time" in msg
    assert "Time: 2026-01-01 00:00:00 UTC" in msg


def test_format_telegram_alert_session_and_delay_labels() -> None:
    t = datetime(2026, 6, 15, 14, 30, tzinfo=timezone.utc)
    closed = format_telegram_alert(
        symbol="xom",
        current_price=Decimal("50"),
        threshold_price=Decimal("51"),
        market_session="closed_weekend",
        is_delayed=True,
        source="stooq",
        quote_time=t,
    )
    assert "Session: Closed" in closed
    assert "Data: Delayed" in closed
    assert "XOM" in closed
    assert "$50.00" in closed
    assert "$51.00" in closed

    assert "Session: Pre-market" in format_telegram_alert(
        symbol="A",
        current_price=Decimal("1"),
        threshold_price=Decimal("2"),
        market_session="premarket",
        is_delayed=False,
        source="s",
        quote_time=t,
    )
    assert "Session: After-hours" in format_telegram_alert(
        symbol="B",
        current_price=Decimal("1"),
        threshold_price=Decimal("2"),
        market_session="afterhours",
        is_delayed=False,
        source="s",
        quote_time=t,
    )
    assert "Session: Custom Label" in format_telegram_alert(
        symbol="C",
        current_price=Decimal("1"),
        threshold_price=Decimal("2"),
        market_session="custom_label",
        is_delayed=False,
        source="s",
        quote_time=t,
    )

    unknown_delay = format_telegram_alert(
        symbol="AAA",
        current_price=Decimal("1"),
        threshold_price=Decimal("2"),
        market_session=None,
        is_delayed=None,
        source="p",
        quote_time=None,
    )
    assert "Session: Unknown" in unknown_delay
    assert "Data: Unknown" in unknown_delay
    assert "Time: Unknown" in unknown_delay


def test_is_quote_stale_respects_max_age_and_missing_timestamp() -> None:
    now = datetime(2026, 3, 1, 15, 0, tzinfo=timezone.utc)
    fresh = _q(quote_time=now - timedelta(seconds=30))
    assert is_quote_stale(fresh, now, 120) is False
    assert is_quote_stale(fresh, now, 0) is False
    old = _q(quote_time=now - timedelta(seconds=400))
    assert is_quote_stale(old, now, 300) is True
    unknown = _q(quote_time=None)
    assert is_quote_stale(unknown, now, 60) is True


def test_process_rule_persists_history_and_updates_last_alert(db_session) -> None:
    rule = AlertRule(
        symbol="AAPL",
        threshold_price=Decimal("200"),
        active=True,
        cooldown_minutes=30,
    )
    db_session.add(rule)
    db_session.commit()
    db_session.refresh(rule)

    now = datetime(2026, 3, 1, 15, 0, tzinfo=timezone.utc)
    q = _q(symbol="AAPL", price=Decimal("199"), quote_time=now)
    tg = FakeTelegram()
    assert process_rule(db_session, rule, q, now, tg, 0) is True
    assert len(tg.messages) == 1

    db_session.refresh(rule)
    assert rule.last_alert_at is not None
    assert rule.last_triggered_at is not None
    assert rule.last_checked_at is not None
    assert rule.last_seen_price == Decimal("199")
    assert rule.last_error is None
    stored = rule.last_alert_at
    if stored.tzinfo is None:
        stored = stored.replace(tzinfo=timezone.utc)
    assert stored == now

    rows = db_session.scalars(select(AlertHistory)).all()
    assert len(rows) == 1
    assert rows[0].price_at_alert == Decimal("199")
    assert rows[0].rule_id == rule.id


def test_process_rule_skips_stale_quote(db_session) -> None:
    rule = AlertRule(
        symbol="AAPL",
        threshold_price=Decimal("200"),
        active=True,
        cooldown_minutes=0,
    )
    db_session.add(rule)
    db_session.commit()
    db_session.refresh(rule)

    now = datetime(2026, 3, 1, 15, 0, tzinfo=timezone.utc)
    old_time = now - timedelta(minutes=30)
    q = _q(price=Decimal("1"), quote_time=old_time)
    tg = FakeTelegram()
    assert process_rule(db_session, rule, q, now, tg, max_quote_age_seconds=600) is False
    assert not tg.messages
    db_session.refresh(rule)
    assert "stale quote" in (rule.last_error or "")
    assert rule.last_seen_price == Decimal("1")


def test_process_rule_skips_when_telegram_fails(db_session) -> None:
    rule = AlertRule(
        symbol="AAPL",
        threshold_price=Decimal("200"),
        active=True,
        cooldown_minutes=30,
    )
    db_session.add(rule)
    db_session.commit()
    db_session.refresh(rule)

    class FailingTelegram(FakeTelegram):
        def send_message(self, text: str) -> bool:
            return False

    now = datetime.now(timezone.utc)
    q = _q(price=Decimal("100"), quote_time=now)
    assert process_rule(db_session, rule, q, now, FailingTelegram(), 0) is False
    assert db_session.scalars(select(AlertHistory)).first() is None
    db_session.refresh(rule)
    assert rule.last_error == "telegram delivery failed"


def test_run_monitor_cycle_counts_sent_alerts(db_session) -> None:
    r1 = AlertRule(
        symbol="AAA",
        threshold_price=Decimal("10"),
        active=True,
        cooldown_minutes=0,
    )
    r2 = AlertRule(
        symbol="BBB",
        threshold_price=Decimal("10"),
        active=True,
        cooldown_minutes=0,
    )
    db_session.add_all([r1, r2])
    db_session.commit()
    db_session.refresh(r1)
    db_session.refresh(r2)

    now = datetime.now(timezone.utc)
    prices = MockPriceProvider(
        {"AAA": Decimal("5"), "BBB": Decimal("20")},
        quote_times={"AAA": now, "BBB": now},
    )
    n = run_monitor_cycle(db_session, [r1, r2], prices, FakeTelegram(), now=now)
    assert n == 1
    assert prices.calls == ["AAA", "BBB"]


def test_run_monitor_cycle_fetches_each_unique_symbol_once(db_session) -> None:
    r1 = AlertRule(
        symbol="ZZZ",
        threshold_price=Decimal("10"),
        active=True,
        cooldown_minutes=0,
    )
    r2 = AlertRule(
        symbol="ZZZ",
        threshold_price=Decimal("5"),
        active=True,
        cooldown_minutes=0,
    )
    db_session.add_all([r1, r2])
    db_session.commit()
    db_session.refresh(r1)
    db_session.refresh(r2)

    now = datetime.now(timezone.utc)
    prices = MockPriceProvider({"ZZZ": Decimal("1")}, quote_times={"ZZZ": now})
    n = run_monitor_cycle(db_session, [r1, r2], prices, FakeTelegram(), now=now)
    assert n == 2
    assert prices.calls == ["ZZZ"]


def test_fetch_quotes_for_symbols_respects_order_and_keys() -> None:
    p = MockPriceProvider({"A": Decimal("1"), "B": Decimal("2")})
    out = fetch_quotes_for_symbols(["B", "A"], p)
    assert out["B"] is not None and out["B"].price == Decimal("2")
    assert out["A"] is not None and out["A"].price == Decimal("1")
    assert p.calls == ["B", "A"]

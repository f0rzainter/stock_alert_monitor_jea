from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import logging

from sqlalchemy.orm import Session

from app.models import AlertHistory, AlertRule
from app.services.price_service import PriceProvider
from app.services.quote import Quote
from app.services.telegram_service import TelegramService

logger = logging.getLogger(__name__)


def is_cooldown_active(rule: AlertRule, now: datetime) -> bool:
    if rule.last_alert_at is None:
        return False
    if rule.cooldown_minutes <= 0:
        return False
    delta = timedelta(minutes=rule.cooldown_minutes)
    return now < (rule.last_alert_at + delta)


def should_trigger_alert(rule: AlertRule, current_price: Decimal, now: datetime) -> bool:
    if not rule.active:
        return False
    if current_price > rule.threshold_price:
        return False
    if is_cooldown_active(rule, now):
        return False
    return True


def _format_price_usd(amount: Decimal) -> str:
    q = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"${q}"


def _session_plain_english(market_session: str | None) -> str:
    if not market_session:
        return "Unknown"
    key = market_session.strip().lower()
    if key in ("closed", "closed_weekend"):
        return "Closed"
    if key == "open":
        return "Open"
    if key == "premarket":
        return "Pre-market"
    if key == "regular":
        return "Regular session"
    if key == "afterhours":
        return "After-hours"
    raw = market_session.replace("_", " ").strip()
    return raw.title()


def _delay_plain_english(is_delayed: bool | None) -> str:
    if is_delayed is True:
        return "Delayed"
    if is_delayed is False:
        return "Real-time"
    return "Unknown"


def _format_quote_time_utc(quote_time: datetime | None) -> str:
    if quote_time is None:
        return "Unknown"
    utc = quote_time.astimezone(timezone.utc)
    return utc.strftime("%Y-%m-%d %H:%M:%S UTC")


def format_telegram_alert(
    *,
    symbol: str,
    current_price: Decimal,
    threshold_price: Decimal,
    market_session: str | None,
    is_delayed: bool | None,
    source: str,
    quote_time: datetime | None,
) -> str:
    sym = symbol.strip().upper()
    price_s = _format_price_usd(current_price)
    threshold_s = _format_price_usd(threshold_price)
    session_s = _session_plain_english(market_session)
    delay_s = _delay_plain_english(is_delayed)
    time_s = _format_quote_time_utc(quote_time)
    return (
        f"Stock Alert\n\n"
        f"{sym} reached your target.\n"
        f"Current price: {price_s}\n"
        f"Target price: {threshold_s}\n\n"
        f"Session: {session_s}\n"
        f"Data: {delay_s}\n"
        f"Source: {source}\n"
        f"Time: {time_s}"
    )


def build_alert_message(rule: AlertRule, quote: Quote) -> str:
    return format_telegram_alert(
        symbol=rule.symbol,
        current_price=quote.price,
        threshold_price=rule.threshold_price,
        market_session=quote.market_session,
        is_delayed=quote.is_delayed,
        source=quote.source,
        quote_time=quote.quote_time,
    )


def _utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def quote_age_seconds(quote: Quote, now: datetime) -> float | None:
    if quote.quote_time is None:
        return None
    return (_utc(now) - _utc(quote.quote_time)).total_seconds()


def is_quote_stale(quote: Quote, now: datetime, max_age_seconds: int) -> bool:
    if max_age_seconds <= 0:
        return False
    if quote.quote_time is None:
        return True
    age = quote_age_seconds(quote, now)
    return age is None or age > max_age_seconds


def process_rule(
    db: Session,
    rule: AlertRule,
    quote: Quote | None,
    now: datetime,
    telegram: TelegramService,
    max_quote_age_seconds: int = 0,
) -> bool:
    """
    Evaluate rule, update operational fields, send alert if warranted.
    Returns True if an alert was sent.
    """
    rule.last_checked_at = now

    if quote is None:
        rule.last_error = "no quote available"
        db.commit()
        logger.warning(
            "rule_eval rule_id=%s symbol=%s outcome=no_quote db_updated=last_checked_at,last_error",
            rule.id,
            rule.symbol,
        )
        return False

    rule.last_seen_price = quote.price

    if is_quote_stale(quote, now, max_quote_age_seconds):
        age = quote_age_seconds(quote, now)
        rule.last_error = (
            f"stale quote (max_age_s={max_quote_age_seconds}, age_s={age}, as_of={quote.quote_time})"
        )
        db.commit()
        logger.info(
            "rule_eval rule_id=%s symbol=%s outcome=stale_quote source=%s max_age_s=%s age_s=%s as_of=%s db_updated=last_checked_at,last_seen_price,last_error",
            rule.id,
            rule.symbol,
            quote.source,
            max_quote_age_seconds,
            age,
            quote.quote_time,
        )
        return False

    if not should_trigger_alert(rule, quote.price, now):
        rule.last_error = None
        db.commit()
        logger.info(
            "rule_eval rule_id=%s symbol=%s outcome=no_trigger price=%s threshold=%s cooldown_active=%s "
            "db_updated=last_checked_at,last_seen_price,last_error_cleared",
            rule.id,
            rule.symbol,
            quote.price,
            rule.threshold_price,
            is_cooldown_active(rule, now),
        )
        return False

    message = build_alert_message(rule, quote)
    ok = telegram.send_message(message)
    if not ok:
        rule.last_error = "telegram delivery failed"
        db.commit()
        logger.error(
            "rule_eval rule_id=%s symbol=%s outcome=telegram_failed db_updated=last_checked_at,last_seen_price,last_error",
            rule.id,
            rule.symbol,
        )
        return False

    history = AlertHistory(
        rule_id=rule.id,
        symbol=rule.symbol,
        threshold_price=rule.threshold_price,
        price_at_alert=quote.price,
        message=message,
    )
    db.add(history)
    rule.last_alert_at = now
    rule.last_triggered_at = now
    rule.last_error = None
    db.commit()
    logger.info(
        "rule_eval rule_id=%s symbol=%s outcome=alert_sent price=%s db_updated=last_checked_at,last_seen_price,last_triggered_at,last_alert_at,history",
        rule.id,
        rule.symbol,
        quote.price,
    )
    return True


def fetch_quotes_for_symbols(
    symbols: list[str],
    price_provider: PriceProvider,
) -> dict[str, Quote | None]:
    """Fetch each symbol once (caller should pass deduplicated symbols)."""
    out: dict[str, Quote | None] = {}
    for sym in symbols:
        try:
            out[sym] = price_provider.get_quote(sym)
        except Exception:
            logger.exception("Quote fetch failed for %s", sym)
            out[sym] = None
    return out


def run_monitor_cycle(
    db: Session,
    rules: list[AlertRule],
    price_provider: PriceProvider,
    telegram: TelegramService,
    now: datetime | None = None,
    *,
    max_quote_age_seconds: int = 0,
    quotes_by_symbol: dict[str, Quote | None] | None = None,
) -> int:
    """
    Fetch quotes (once per unique symbol) and process all rules.
    Returns count of alerts sent.
    """
    if now is None:
        now = datetime.now(timezone.utc)

    if quotes_by_symbol is None:
        unique = sorted({r.symbol.strip().upper() for r in rules})
        quotes_by_symbol = fetch_quotes_for_symbols(unique, price_provider)
        miss = [s for s, q in quotes_by_symbol.items() if q is None]
        hit = [s for s, q in quotes_by_symbol.items() if q is not None]
        logger.info(
            "monitor_cycle quote_fetch summary symbols_requested=%s ok=%s miss=%s miss_list=%s",
            unique,
            hit,
            miss,
            miss,
        )

    sent = 0
    for rule in rules:
        sym = rule.symbol.strip().upper()
        q = quotes_by_symbol.get(sym)
        try:
            if process_rule(db, rule, q, now, telegram, max_quote_age_seconds):
                sent += 1
        except Exception:
            logger.exception("Error processing rule id=%s", rule.id)
            db.rollback()
    return sent

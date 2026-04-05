"""
Polls active alert rules on an interval and triggers Telegram notifications.

Safe to restart: cooldown and history live in Postgres; each cycle reloads rules.
Run: python -m app.worker.monitor
"""

import logging
import sys
import time
from datetime import datetime, timezone

from sqlalchemy import select

from app.config import get_settings
from app.db import get_session_factory
from app.models import AlertRule
from app.services.alert_engine import run_monitor_cycle
from app.services.market_session import should_run_monitor
from app.services.price_service import get_provider_from_env
from app.services.telegram_service import TelegramService
from app.services.worker_heartbeat import record_successful_cycle

logger = logging.getLogger(__name__)


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        stream=sys.stdout,
    )


def load_active_rules(session) -> list[AlertRule]:
    q = select(AlertRule).where(AlertRule.active.is_(True)).order_by(AlertRule.id)
    return list(session.scalars(q).all())


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)

    telegram = TelegramService.from_settings(settings)
    if not telegram.configured:
        logger.warning(
            "TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID missing; alerts will fail until set.",
        )

    provider = get_provider_from_env()
    SessionLocal = get_session_factory()
    interval = settings.monitor_interval_seconds

    logger.info("Stock monitor worker started (interval=%ss)", interval)

    mode = settings.market_session_mode

    while True:
        try:
            now = datetime.now(timezone.utc)
            with SessionLocal() as db:
                logger.info(
                    "monitor_cycle event=tick now_utc=%s market_session_mode=%s",
                    now.isoformat(),
                    mode,
                )
                if should_run_monitor(now, mode):
                    rules = load_active_rules(db)
                    syms = sorted({r.symbol.strip().upper() for r in rules})
                    logger.info(
                        "monitor_cycle event=evaluate active_rules=%d symbols=%s",
                        len(rules),
                        syms or [],
                    )
                    n = run_monitor_cycle(
                        db,
                        rules,
                        provider,
                        telegram,
                        now=now,
                        max_quote_age_seconds=settings.max_quote_age_seconds,
                    )
                    logger.info(
                        "monitor_cycle event=cycle_done alerts_sent=%d (rules were persisted if any were evaluated)",
                        n,
                    )
                else:
                    logger.info(
                        "monitor_cycle event=skipped reason=outside_market_session mode=%s "
                        "(rules are not loaded; last_checked_at / last_seen_price stay unchanged)",
                        mode,
                    )
                record_successful_cycle(db, now)
        except Exception:
            logger.exception("Monitor cycle failed")
        time.sleep(interval)


if __name__ == "__main__":
    main()

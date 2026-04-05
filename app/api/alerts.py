from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import AlertHistory
from app.schemas import AlertHistoryRead, TestAlertRequest, TestAlertResponse
from app.services.alert_engine import format_telegram_alert
from app.services.telegram_service import TelegramService

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("/history", response_model=list[AlertHistoryRead])
def list_alert_history(
    rule_id: int | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[AlertHistory]:
    q = select(AlertHistory).order_by(AlertHistory.sent_at.desc()).limit(limit)
    if rule_id is not None:
        q = q.where(AlertHistory.rule_id == rule_id)
    return list(db.scalars(q).all())


@router.post(
    "/test",
    response_model=TestAlertResponse,
    status_code=status.HTTP_200_OK,
)
def send_test_alert(
    body: TestAlertRequest | None = Body(default=None),
) -> TestAlertResponse:
    """
    Send a one-off Telegram message to verify bot token and chat id.
    Does not evaluate rules or quotes.
    """
    settings = get_settings()
    tg = TelegramService.from_settings(settings)
    if not tg.configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Telegram is not configured (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID).",
        )
    text = (body.message if body and body.message else "").strip() or format_telegram_alert(
        symbol="TEST",
        current_price=Decimal("100.00"),
        threshold_price=Decimal("100.00"),
        market_session="regular",
        is_delayed=False,
        source="Test alert (API) - no rule was triggered",
        quote_time=datetime.now(timezone.utc),
    )
    ok = tg.send_message(text)
    if ok:
        return TestAlertResponse(ok=True, detail="Telegram accepted the message.")
    return TestAlertResponse(ok=False, detail="Telegram send failed after retries; check logs.")

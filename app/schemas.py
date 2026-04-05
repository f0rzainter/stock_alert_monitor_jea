from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from app.market_config import MarketSessionMode


def _coerce_positive_decimal(v: Any) -> Decimal:
    if isinstance(v, float):
        raise ValueError(
            "threshold_price must not be a JSON float; use a string (e.g. '123.45') or integer.",
        )
    if isinstance(v, Decimal):
        return v
    if isinstance(v, int):
        return Decimal(v)
    if isinstance(v, str):
        try:
            return Decimal(v.strip())
        except InvalidOperation as e:
            raise ValueError("threshold_price is not a valid decimal") from e
    raise ValueError("threshold_price must be a string, integer, or Decimal")


def _coerce_optional_positive_decimal(v: Any) -> Decimal | None:
    if v is None:
        return None
    return _coerce_positive_decimal(v)


PositiveDecimal = Annotated[Decimal, BeforeValidator(_coerce_positive_decimal)]
OptionalPositiveDecimal = Annotated[
    Decimal | None,
    BeforeValidator(_coerce_optional_positive_decimal),
]


class AlertRuleBase(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=32)
    threshold_price: PositiveDecimal = Field(..., gt=0)
    active: bool = True
    cooldown_minutes: int = Field(default=60, ge=0)


class AlertRuleCreate(AlertRuleBase):
    pass


class AlertRuleUpdate(BaseModel):
    symbol: str | None = Field(default=None, min_length=1, max_length=32)
    threshold_price: OptionalPositiveDecimal = Field(default=None, gt=0)
    active: bool | None = None
    cooldown_minutes: int | None = Field(default=None, ge=0)


class AlertRuleRead(AlertRuleBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    last_alert_at: datetime | None
    last_checked_at: datetime | None
    last_seen_price: Decimal | None
    last_triggered_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime


class AlertHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    rule_id: int
    symbol: str
    threshold_price: Decimal
    price_at_alert: Decimal
    message: str
    sent_at: datetime


class WorkerStatusRead(BaseModel):
    last_successful_cycle_at: datetime | None
    monitor_interval_seconds: int
    market_session_mode: MarketSessionMode
    within_market_session: bool
    stale: bool
    stale_threshold_seconds: int


class TestAlertRequest(BaseModel):
    message: str | None = Field(default=None, max_length=3500)


class TestAlertResponse(BaseModel):
    ok: bool
    detail: str

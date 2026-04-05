from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas import AlertRuleCreate, AlertRuleUpdate


def test_reject_float_threshold_on_create() -> None:
    with pytest.raises(ValidationError) as exc:
        AlertRuleCreate(symbol="AAPL", threshold_price=10.5)  # type: ignore[arg-type]
    assert "float" in str(exc.value).lower()


def test_accept_string_and_int_threshold() -> None:
    r = AlertRuleCreate(symbol="AAPL", threshold_price="10.50")
    assert r.threshold_price == Decimal("10.50")
    r2 = AlertRuleCreate(symbol="AAPL", threshold_price=10)
    assert r2.threshold_price == Decimal(10)


def test_update_optional_threshold_rejects_float() -> None:
    with pytest.raises(ValidationError):
        AlertRuleUpdate(threshold_price=1.2)  # type: ignore[arg-type]

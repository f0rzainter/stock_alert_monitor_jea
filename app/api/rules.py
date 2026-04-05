from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import AlertRule
from app.schemas import AlertRuleCreate, AlertRuleRead, AlertRuleUpdate

router = APIRouter(prefix="/rules", tags=["rules"])


@router.post("", response_model=AlertRuleRead, status_code=status.HTTP_201_CREATED)
def create_rule(payload: AlertRuleCreate, db: Session = Depends(get_db)) -> AlertRule:
    rule = AlertRule(
        symbol=payload.symbol.strip().upper(),
        threshold_price=payload.threshold_price,
        active=payload.active,
        cooldown_minutes=payload.cooldown_minutes,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


@router.get("", response_model=list[AlertRuleRead])
def list_rules(
    active_only: bool = False,
    db: Session = Depends(get_db),
) -> list[AlertRule]:
    q = select(AlertRule).order_by(AlertRule.id)
    if active_only:
        q = q.where(AlertRule.active.is_(True))
    return list(db.scalars(q).all())


@router.get("/{rule_id}", response_model=AlertRuleRead)
def get_rule(rule_id: int, db: Session = Depends(get_db)) -> AlertRule:
    rule = db.get(AlertRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found")
    return rule


@router.patch("/{rule_id}", response_model=AlertRuleRead)
def update_rule(
    rule_id: int,
    payload: AlertRuleUpdate,
    db: Session = Depends(get_db),
) -> AlertRule:
    rule = db.get(AlertRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found")
    data = payload.model_dump(exclude_unset=True)
    if "symbol" in data and data["symbol"] is not None:
        data["symbol"] = data["symbol"].strip().upper()
    for key, value in data.items():
        setattr(rule, key, value)
    rule.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(rule)
    return rule


@router.delete("/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule(rule_id: int, db: Session = Depends(get_db)) -> None:
    rule = db.get(AlertRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found")
    db.delete(rule)
    db.commit()

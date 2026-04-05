from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True)
class Quote:
    """Point-in-time quote metadata from a price provider."""

    symbol: str
    price: Decimal
    quote_time: datetime | None
    source: str
    market_session: str | None
    is_delayed: bool | None

import logging
import os
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

import httpx

from app.services.market_session import session_label_for_quote_instant
from app.services.quote import Quote

logger = logging.getLogger(__name__)


class PriceProvider(ABC):
    """Pluggable source of latest stock quotes."""

    @abstractmethod
    def get_quote(self, symbol: str) -> Quote | None:
        """Return a quote or None if unavailable."""


def normalize_us_symbol(symbol: str) -> str:
    s = symbol.strip().upper()
    if not s:
        return s
    if "." in s:
        return s
    return f"{s}.US"


class StooqPriceProvider(PriceProvider):
    """
    Fetches delayed quotes from Stooq (no API key).
    US symbols should be passed as e.g. AAPL or AAPL.US.
    """

    BASE = "https://stooq.com/q/l/"
    SOURCE = "stooq"

    def __init__(self, timeout_seconds: float = 15.0) -> None:
        self.timeout_seconds = timeout_seconds

    def get_quote(self, symbol: str) -> Quote | None:
        display = symbol.strip().upper()
        sym = normalize_us_symbol(symbol)
        params = {"s": sym.lower(), "f": "sd2t2ohlcv", "h": "", "e": "csv"}
        try:
            timeout = httpx.Timeout(self.timeout_seconds, connect=10.0)
            with httpx.Client(timeout=timeout) as client:
                r = client.get(self.BASE, params=params)
                r.raise_for_status()
        except httpx.HTTPError as e:
            logger.warning("Stooq request failed for %s: %s", symbol, e)
            return None
        return self._parse_csv(display, r.text)

    def _parse_csv(self, display_symbol: str, text: str) -> Quote | None:
        lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
        if len(lines) < 2:
            return None
        header = [h.strip().lower() for h in lines[0].split(",")]
        parts = lines[1].split(",")
        try:
            close_idx = header.index("close")
        except ValueError:
            return None
        if close_idx >= len(parts):
            return None
        raw = parts[close_idx].strip()
        if not raw or raw == "N/D":
            return None
        try:
            price = Decimal(raw)
        except InvalidOperation:
            logger.warning("Invalid price value from Stooq: %r", raw)
            return None

        quote_time_utc: datetime | None = None
        try:
            date_idx = header.index("date")
            time_idx = header.index("time")
            if date_idx < len(parts) and time_idx < len(parts):
                quote_time_utc = _parse_stooq_datetime(parts[date_idx].strip(), parts[time_idx].strip())
        except (ValueError, IndexError):
            pass

        session = None
        if quote_time_utc is not None:
            session = session_label_for_quote_instant(quote_time_utc)

        return Quote(
            symbol=display_symbol,
            price=price,
            quote_time=quote_time_utc,
            source=self.SOURCE,
            market_session=session,
            is_delayed=True,
        )


def _parse_stooq_datetime(date_s: str, time_s: str) -> datetime | None:
    if not date_s or not time_s or date_s == "N/D":
        return None
    time_s = time_s.strip()
    dt_local: datetime | None = None
    for tf in ("%H:%M:%S", "%H%M%S"):
        try:
            dt_local = datetime.strptime(f"{date_s.strip()} {time_s}", f"%Y-%m-%d {tf}")
            break
        except ValueError:
            continue
    if dt_local is None:
        return None
    from zoneinfo import ZoneInfo

    eastern = dt_local.replace(tzinfo=ZoneInfo("America/New_York"))
    return eastern.astimezone(timezone.utc)


def get_provider_from_env() -> PriceProvider:
    """
    Select provider via PRICE_PROVIDER (default: stooq).
    Use mock for local tests or offline demos.
    """
    from app.config import get_settings

    settings = get_settings()
    kind = os.getenv("PRICE_PROVIDER", "stooq").strip().lower()
    if kind == "mock":
        return MockPriceProvider()
    return StooqPriceProvider(timeout_seconds=settings.price_http_timeout_seconds)


class MockPriceProvider(PriceProvider):
    """Test double: map symbol -> fixed price and optional quote timestamps."""

    SOURCE = "mock"

    def __init__(
        self,
        prices: dict[str, Decimal] | None = None,
        *,
        quote_times: dict[str, datetime] | None = None,
        market_sessions: dict[str, str | None] | None = None,
        is_delayed: bool | None = False,
    ) -> None:
        self.prices: dict[str, Decimal] = prices or {}
        self.quote_times: dict[str, datetime] = quote_times or {}
        self.market_sessions: dict[str, str | None] = market_sessions or {}
        self.is_delayed_default: bool | None = is_delayed
        self.calls: list[str] = []

    def _resolve_key(self, symbol: str) -> tuple[str, Decimal] | None:
        key = symbol.strip().upper()
        if key in self.prices:
            return key, self.prices[key]
        dotted = normalize_us_symbol(symbol)
        base = dotted.split(".")[0]
        if base in self.prices:
            return base, self.prices[base]
        if dotted in self.prices:
            return dotted, self.prices[dotted]
        return None

    def get_quote(self, symbol: str) -> Quote | None:
        key = symbol.strip().upper()
        self.calls.append(key)
        resolved = self._resolve_key(symbol)
        if resolved is None:
            return None
        sym_key, price = resolved
        qt = self.quote_times.get(sym_key) or self.quote_times.get(key)
        ms = self.market_sessions.get(sym_key) or self.market_sessions.get(key)
        return Quote(
            symbol=sym_key,
            price=price,
            quote_time=qt,
            source=self.SOURCE,
            market_session=ms,
            is_delayed=self.is_delayed_default,
        )

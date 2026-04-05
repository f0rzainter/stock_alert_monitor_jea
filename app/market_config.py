from enum import Enum


class MarketSessionMode(str, Enum):
    """When the worker is allowed to fetch prices and evaluate rules (US equities, America/New_York)."""

    regular_only = "regular_only"
    include_premarket = "include_premarket"
    include_afterhours = "include_afterhours"
    always_on = "always_on"

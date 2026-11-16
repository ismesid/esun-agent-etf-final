"""The data layer's code (joyce's mvp) is reused, unmodified, so nodes outside the 150 go through the same
HTTP client (same raw archive and cache keys) and the same TWSE/TPEx/FinMind parsers as the 150."""
from __future__ import annotations

import sys
from pathlib import Path

JOYCE = Path(__file__).resolve().parents[3] / "joyce's mvp"
if str(JOYCE) not in sys.path:
    sys.path.insert(0, str(JOYCE))

from src.data.http import HttpClient  # noqa: E402,F401
from src.data.providers.base import ProviderError  # noqa: E402,F401
from src.data.providers.finmind import FinMindProvider, MonthlyRevenueProvider  # noqa: E402,F401
from src.data.providers.tpex import TPExProvider  # noqa: E402,F401
from src.data.providers.twse import TWSEProvider  # noqa: E402,F401


class TickerBook:
    """Stands in for UniverseLoader, which only accepts the official 150. FinMindProvider and
    MonthlyRevenueProvider only call get_stock_info."""

    def __init__(self, markets: dict[str, str]):  # ticker -> "TWSE" / "TPEx"
        self.markets = markets

    def get_stock_info(self, ticker: str) -> dict:
        return {"ticker": ticker, "name": "", "market": self.markets[ticker]}

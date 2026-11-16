"""Input boundaries: universe, official DataPack, and the previous-close price book."""
from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

import pandas as pd

from .accounting import AccountingError, PortfolioState, Position, day, decimal, is_ticker

ROOT = Path(__file__).resolve().parent.parent


def load_universe(path: Path | None = None) -> frozenset[str]:
    path = path or ROOT / "config/universe.csv"
    with open(path, encoding="utf-8-sig", newline="") as handle:
        tickers = [row["ticker"] for row in csv.DictReader(handle)]
    if len(tickers) != len(set(tickers)) or not all(is_ticker(t) for t in tickers):
        raise AccountingError("Universe must contain unique four-digit tickers")
    return frozenset(tickers)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


class DataPackNotReady(AccountingError):
    """The organizer has no settlement for the previous session yet; download again later."""


@dataclass(frozen=True)
class DataPack:
    """Organizer DataPack v3.0 (spec v4.3 sec. 2): settled account at as_of_date close."""

    team_id: str
    trade_date: str
    as_of_date: str | None
    state: PortfolioState
    nav_tradable: Decimal
    holding_closes: dict[str, Decimal]
    receivable_shares: dict[str, int]
    missing: tuple[str, ...]
    sha256: str = field(compare=False)


def load_datapack(path: Path) -> DataPack:
    raw = Path(path).read_bytes()
    data = json.loads(raw, parse_float=Decimal)
    if data.get("doc_type") != "DataPack":
        raise AccountingError("Not a DataPack document")
    trade_date = day(data["trade_date"])
    as_of = data["as_of_date"]
    if as_of is not None:
        day(as_of)
    missing = tuple(data.get("missing", []))
    account, holdings = data.get("account"), data.get("holdings")
    # null is not "no holdings": it means the settlement does not exist yet.
    if "prev_settlement" in missing or account is None or holdings is None:
        raise DataPackNotReady("Previous settlement not produced; re-download the DataPack")
    positions: dict[str, Position] = {}
    closes: dict[str, Decimal] = {}
    receivable: dict[str, int] = {}
    market_value = Decimal(0)
    for row in holdings:
        code, shares = row["code"], row["shares"]
        if row.get("receivable_shares"):
            receivable[code] = row["receivable_shares"]
        if shares > 0:
            positions[code] = Position(code, shares)
        if row.get("close_price") is not None:
            closes[code] = decimal(row["close_price"])
            market_value += closes[code] * shares  # null close counts as 0, as the organizer does
    cash, nav = decimal(account["cash"]), decimal(account["nav_tradable"])
    if abs(cash + market_value - nav) > 1:
        raise AccountingError("DataPack nav_tradable differs from cash + sum(shares * close_price)")
    if account["holdings_count"] != len(positions):
        raise AccountingError("DataPack holdings_count differs from holdings with shares > 0")
    state = PortfolioState(
        cash=cash,
        positions=positions,
        as_of_date=as_of,
        violations=data["compliance"]["violations"],
    )
    return DataPack(
        data["team_id"], trade_date, as_of, state, nav, closes, receivable, missing,
        hashlib.sha256(raw).hexdigest(),
    )


@dataclass(frozen=True)
class PriceBook:
    """Official daily closes. Wide float frame: index = trading day, columns = ticker."""

    closes: pd.DataFrame

    @classmethod
    def from_parquet(cls, path: Path) -> "PriceBook":
        frame = pd.read_parquet(path)
        if not isinstance(frame.index, pd.DatetimeIndex) or not frame.index.is_monotonic_increasing:
            raise AccountingError("Price book index must be an ascending DatetimeIndex")
        return cls(frame.astype("float64"))

    def previous(self, trade_date: str) -> tuple[str, dict[str, Decimal]]:
        """Last session strictly before trade_date and its official closes."""
        earlier = self.closes.index[self.closes.index < pd.Timestamp(day(trade_date))]
        if earlier.empty:
            raise AccountingError("No price history before the trade date")
        row = self.closes.loc[earlier[-1]].dropna()
        return earlier[-1].date().isoformat(), {
            str(ticker): Decimal(str(value)) for ticker, value in row.items() if value > 0
        }

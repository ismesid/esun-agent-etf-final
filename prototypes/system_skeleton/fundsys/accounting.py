"""Accounting primitives. Money is Decimal at every boundary; binary floats are rejected."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal


class AccountingError(ValueError):
    """Invalid input must never silently alter the ledger."""


def decimal(value) -> Decimal:
    if isinstance(value, (float, bool)):
        raise AccountingError("Accounting values require Decimal, int or decimal string")
    try:
        result = Decimal(value)
    except (ValueError, TypeError, ArithmeticError) as exc:
        raise AccountingError("Invalid decimal value") from exc
    if not result.is_finite():
        raise AccountingError("Non-finite accounting value")
    return result


def day(value: str) -> str:
    try:
        ok = date.fromisoformat(value).isoformat() == value
    except (TypeError, ValueError):
        ok = False
    if not ok:
        raise AccountingError("Date must be YYYY-MM-DD")
    return value


def is_ticker(value) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 4
        and value.isascii()
        and value.isdigit()
    )


@dataclass(frozen=True)
class Position:
    ticker: str
    shares: int

    def __post_init__(self) -> None:
        if not is_ticker(self.ticker):
            raise AccountingError("Invalid four-digit ticker")
        if type(self.shares) is not int or self.shares <= 0:
            raise AccountingError("Position shares must be a positive integer")


@dataclass(frozen=True)
class TradeOrder:
    ticker: str
    side: Literal["BUY", "SELL"]
    shares: int
    decision_ref: str | None = None

    def __post_init__(self) -> None:
        Position(self.ticker, self.shares)
        if self.shares % 1000:
            raise AccountingError("Orders must be whole 1,000-share lots")
        if self.side not in {"BUY", "SELL"}:
            raise AccountingError("Only BUY and SELL are supported")


@dataclass(frozen=True)
class Policy:
    """Official limits (D-Plan guide v4.3) and the fee schedule used for cash estimates."""

    min_holdings: int = 20
    max_holdings: int = 30
    tsmc_cap: Decimal = Decimal("0.25")
    stock_cap: Decimal = Decimal("0.10")
    cash_cap: Decimal = Decimal("0.25")
    lot_size: int = 1000
    commission_rate: Decimal = Decimal("0.001425")
    sell_tax_rate: Decimal = Decimal("0.003")
    # Fee rounding is not confirmed by the organizer (see research/30 section 3).
    quantum: Decimal = Decimal("0.01")

    def cap(self, ticker: str) -> Decimal:
        return self.tsmc_cap if ticker == "2330" else self.stock_cap

    def fees(self, gross: Decimal, side: str) -> tuple[Decimal, Decimal]:
        gross = decimal(gross)
        if gross < 0 or side not in {"BUY", "SELL"}:
            raise AccountingError("Invalid fee request")
        commission = (gross * self.commission_rate).quantize(
            self.quantum, rounding=ROUND_HALF_UP
        )
        tax = (
            (gross * self.sell_tax_rate).quantize(self.quantum, rounding=ROUND_HALF_UP)
            if side == "SELL"
            else Decimal(0)
        )
        return commission, tax


@dataclass
class PortfolioState:
    """Settled account state from the organizer's DataPack (as_of_date close)."""

    cash: Decimal
    positions: dict[str, Position] = field(default_factory=dict)
    as_of_date: str | None = None
    violations: int = 0

    def __post_init__(self) -> None:
        self.cash = decimal(self.cash)
        if self.cash < 0:
            raise AccountingError("Negative cash balance")
        if self.as_of_date is not None:
            day(self.as_of_date)
        if any(key != pos.ticker for key, pos in self.positions.items()):
            raise AccountingError("Position dictionary key differs from ticker")

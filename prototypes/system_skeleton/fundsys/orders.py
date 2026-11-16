"""Official order derivation: floor(weight * previous NAV / previous close / 1000) lots."""
from __future__ import annotations

from decimal import Decimal, ROUND_FLOOR

from .accounting import AccountingError, Policy, PortfolioState, TradeOrder, decimal


def target_lots(weight: Decimal, nav: Decimal, close: Decimal, policy: Policy) -> int:
    return int((weight * nav / close / policy.lot_size).to_integral_value(rounding=ROUND_FLOOR))


def derive_orders(
    targets: dict[str, Decimal],
    state: PortfolioState,
    previous_nav: Decimal,
    previous_closes: dict[str, Decimal],
    universe: frozenset[str],
    policy: Policy | None = None,
    decision_refs: dict[str, str] | None = None,
    unchanged: set[str] | None = None,
) -> list[TradeOrder]:
    """Every existing holding must be targeted (or listed unchanged); omission never means sell.

    Prices are the previous settled session's official closes; execution-day bars are not inputs.
    """
    policy = policy or Policy()
    previous_nav = decimal(previous_nav)
    if previous_nav <= 0:
        raise AccountingError("Previous NAV must be positive")
    unchanged = unchanged or set()
    if unchanged - set(state.positions) or unchanged & set(targets):
        raise AccountingError("Unchanged tickers must be existing positions without changed targets")
    if not set(state.positions) <= set(targets) | unchanged:
        raise AccountingError("Every existing holding requires an explicit target")
    weights = {ticker: decimal(value) for ticker, value in targets.items()}
    if sum(weights.values(), Decimal(0)) > 1:
        raise AccountingError("Target weights exceed 100%")
    orders = []
    for ticker in sorted(weights):
        if ticker not in universe:
            raise AccountingError(f"Outside official universe: {ticker}")
        weight = weights[ticker]
        if not 0 <= weight <= policy.cap(ticker):
            raise AccountingError(f"Target weight violates cap: {ticker}")
        close = decimal(previous_closes.get(ticker, "NaN"))
        if close <= 0:
            raise AccountingError(f"Missing positive previous official close: {ticker}")
        shares = target_lots(weight, previous_nav, close, policy) * policy.lot_size
        old = state.positions[ticker].shares if ticker in state.positions else 0
        difference = shares - old
        if difference:
            orders.append(
                TradeOrder(
                    ticker,
                    "BUY" if difference > 0 else "SELL",
                    abs(difference),
                    (decision_refs or {}).get(ticker),
                )
            )
    return orders


def estimate_after(
    state: PortfolioState,
    orders: list[dict] | list[TradeOrder],
    closes: dict[str, Decimal],
    policy: Policy | None = None,
) -> tuple[Decimal, Decimal]:
    """Estimated cash and net buy value after orders, at previous closes (T-1), fees included."""
    policy = policy or Policy()
    cash, net = state.cash, Decimal(0)
    for order in orders:
        ticker, side, shares = (
            (order.ticker, order.side, order.shares)
            if isinstance(order, TradeOrder)
            else (order["ticker"], order["side"], order["shares"])
        )
        gross = decimal(closes[ticker]) * shares
        commission, tax = policy.fees(gross, side)
        sign = 1 if side == "BUY" else -1
        net += gross * sign
        cash -= gross * sign + commission + tax
    return cash, net

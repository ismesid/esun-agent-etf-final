from decimal import Decimal

import pandas as pd
import pytest

from conftest import write_datapack, write_price_book
from fundsys.accounting import AccountingError, PortfolioState, Position, TradeOrder, decimal
from fundsys.inputs import DataPackNotReady, PriceBook, load_datapack
from fundsys.orders import derive_orders


def test_decimal_rejects_binary_floats():
    with pytest.raises(AccountingError):
        decimal(0.1)
    with pytest.raises(AccountingError):
        decimal(True)
    assert decimal("0.1") == Decimal("0.1")


def test_position_and_order_validation():
    with pytest.raises(AccountingError):
        Position("233", 1000)
    with pytest.raises(AccountingError):
        Position("2330", 0)
    with pytest.raises(AccountingError):
        TradeOrder("2330", "BUY", 1500)


def test_derive_orders_floor_formula(universe):
    state = PortfolioState(cash=Decimal("1000000000"))
    orders = derive_orders({"2330": Decimal("0.05")}, state, Decimal("1000000000"),
                           {"2330": Decimal("2585.0")}, universe)
    # floor(0.05 * 1e9 / 2585 / 1000) = floor(19.34) = 19 lots
    assert [(o.ticker, o.side, o.shares) for o in orders] == [("2330", "BUY", 19000)]


def test_every_holding_needs_a_target(universe):
    state = PortfolioState(cash=Decimal(0), positions={"2330": Position("2330", 1000)})
    with pytest.raises(AccountingError, match="explicit target"):
        derive_orders({"2317": Decimal("0.05")}, state, Decimal("1000000000"),
                      {"2317": Decimal("100"), "2330": Decimal("100")}, universe)


@pytest.mark.parametrize("ticker,weight", [("2317", "0.11"), ("2330", "0.26")])
def test_weight_caps(universe, ticker, weight):
    with pytest.raises(AccountingError, match="cap"):
        derive_orders({ticker: Decimal(weight)}, PortfolioState(cash=Decimal(1)), Decimal("1000000000"),
                      {ticker: Decimal("100")}, universe)


def test_ticker_outside_universe_rejected(universe):
    with pytest.raises(AccountingError, match="universe"):
        derive_orders({"9999": Decimal("0.05")}, PortfolioState(cash=Decimal(1)), Decimal("1000000000"),
                      {"9999": Decimal("100")}, universe)


def test_datapack_first_day(tmp_path):
    pack = load_datapack(write_datapack(tmp_path / "d.json", trade_date="2026-10-27", as_of=None,
                                        holdings=[], cash=1000000000.0))
    assert pack.as_of_date is None and pack.state.positions == {}
    assert pack.state.cash == Decimal("1000000000.0") == pack.nav_tradable


def test_datapack_with_holdings_reconciles(tmp_path, holdings):
    pack = load_datapack(write_datapack(tmp_path / "d.json", trade_date="2026-10-28", as_of="2026-10-27",
                                        holdings=holdings, cash=135237741.0))
    assert len(pack.state.positions) == 22
    assert pack.nav_tradable == Decimal("999795141.0")


def test_datapack_not_ready_is_not_an_empty_portfolio(tmp_path):
    path = write_datapack(tmp_path / "d.json", trade_date="2026-10-29", as_of=None, holdings=None,
                          cash=0.0, missing=["prev_settlement"])
    with pytest.raises(DataPackNotReady):
        load_datapack(path)


def test_datapack_nav_mismatch_rejected(tmp_path, holdings):
    path = write_datapack(tmp_path / "d.json", trade_date="2026-10-28", as_of="2026-10-27",
                          holdings=holdings, cash=135237741.0, nav_override=999795999.0)
    with pytest.raises(AccountingError, match="nav_tradable"):
        load_datapack(path)


def test_price_book_previous_session(tmp_path, universe):
    book = PriceBook.from_parquet(write_price_book(tmp_path / "c.parquet", universe, last_session="2026-10-23"))
    as_of, closes = book.previous("2026-10-27")
    assert as_of == "2026-10-23" and set(closes) == set(universe)
    as_of, _ = book.previous("2026-10-23")  # strictly before the trade date
    assert as_of == "2026-10-22"
    with pytest.raises(AccountingError):
        PriceBook(pd.DataFrame({"2330": [1.0]}, index=pd.to_datetime(["2026-10-23"]))).previous("2026-10-23")

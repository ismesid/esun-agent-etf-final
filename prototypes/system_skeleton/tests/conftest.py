"""Synthetic fixtures: DataPacks, a price book and a feature set. Nothing here is market data."""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from fundsys.inputs import load_universe

TEAM = "TEAM_042"
CASH = 135237741.0
# Official DataPack example (spec v4.3 sec. 3.1); 2049 is outside the 150-stock universe and is swapped at runtime.
HOLDINGS = [
    ("1519", 21000, 696.0), ("2049", 107000, 339.5), ("2059", 1000, 13100.0), ("2308", 32000, 2050.0),
    ("2317", 267000, 256.0), ("2330", 73000, 2585.0), ("2345", 10000, 2050.0), ("2376", 79000, 380.0),
    ("2454", 12000, 4920.0), ("2881", 296000, 154.5), ("2882", 331000, 112.0), ("2884", 334000, 45.45),
    ("2887", 416000, 41.45), ("2890", 499000, 45.4), ("2891", 222000, 68.4), ("3017", 10000, 3685.0),
    ("3037", 13000, 1310.0), ("3231", 274000, 189.5), ("3443", 2000, 8375.0), ("3661", 6000, 4180.0),
    ("3711", 57000, 744.0), ("6669", 11000, 2290.0),
]


@pytest.fixture(scope="session")
def universe():
    return load_universe()


@pytest.fixture(scope="session")
def holdings(universe):
    used = {code for code, _, _ in HOLDINGS}
    spare = next(t for t in sorted(universe) if t not in used)
    return [(spare if code == "2049" else code, shares, close) for code, shares, close in HOLDINGS]


def write_datapack(path: Path, *, trade_date, as_of, holdings, cash, missing=(), nav_override=None):
    if as_of is None and not holdings and not missing:
        account, rows = {"cash": cash, "cash_ratio_tradable": 1.0, "nav_tradable": cash, "aum": cash,
                         "receivable_cash": 0.0, "holdings_count": 0}, []
    elif "prev_settlement" in missing:
        account, rows = None, None
    else:
        value = sum(Decimal(str(c)) * s for _, s, c in holdings)
        nav = float(Decimal(str(cash)) + value)
        account = {"cash": cash, "cash_ratio_tradable": cash / nav, "nav_tradable": nav_override or nav,
                   "aum": nav, "receivable_cash": 0.0, "holdings_count": len(holdings)}
        rows = [{"code": c, "shares": s, "receivable_shares": 0, "close_price": p, "tradable_weight": p * s / nav}
                for c, s, p in holdings]
    path.write_text(json.dumps({
        "schema_version": "3.0", "doc_type": "DataPack", "team_id": TEAM, "trade_date": trade_date,
        "as_of_date": as_of, "generated_at": "2026-10-27T05:12:08+08:00", "missing": list(missing),
        "prev_day_orders": {"outcome": "none", "void_reasons": [], "excluded_codes": []},
        "account": account, "holdings": rows,
        "compliance": {"violations": 0, "notices": 0, "incidents": []},
    }), encoding="utf-8")
    return path


def write_price_book(path: Path, universe, *, last_session: str, overlay: dict[str, float] | None = None):
    rng = np.random.default_rng(7)
    dates = pd.bdate_range(end=last_session, periods=30)
    tickers = sorted(universe)
    base = rng.uniform(20, 2500, len(tickers)).round(2)
    steps = rng.normal(0, 0.01, (len(dates), len(tickers)))
    frame = pd.DataFrame((base * np.exp(steps.cumsum(axis=0))).round(2), index=dates, columns=tickers)
    for ticker, close in (overlay or {}).items():
        frame.loc[frame.index[-1], ticker] = close
    frame.to_parquet(path)
    return path


def write_feature_set(root: Path, universe, *, dates, name="demo", rule="shell_demo", status="fixture"):
    rng = np.random.default_rng(11)
    index = pd.MultiIndex.from_product([pd.to_datetime(dates), sorted(universe)], names=["date", "ticker"])
    frame = pd.DataFrame({"score": rng.normal(size=len(index))}, index=index)
    directory = root / name
    directory.mkdir(parents=True)
    frame.to_parquet(directory / "features.parquet")
    (directory / "metadata.json").write_text(json.dumps(
        {"name": name, "version": "0", "rule": rule, "status": status, "features": ["score"]}), encoding="utf-8")
    return directory


@pytest.fixture
def day1(tmp_path, universe):
    """First trading day: all cash, no holdings, as_of_date null."""
    trade_date = "2026-10-27"
    datapack = write_datapack(tmp_path / "dp.json", trade_date=trade_date, as_of=None, holdings=[], cash=1000000000.0)
    closes = write_price_book(tmp_path / "closes.parquet", universe, last_session="2026-10-23")
    features = tmp_path / "features"
    write_feature_set(features, universe, dates=[trade_date])
    return dict(trade_date=trade_date, datapack=datapack, closes=closes, features=features, out=tmp_path / "runs")


@pytest.fixture
def day2(tmp_path, universe, holdings):
    """A later day with the official example's 22 holdings settled on 2026-10-27."""
    trade_date = "2026-10-28"
    datapack = write_datapack(tmp_path / "dp.json", trade_date=trade_date, as_of="2026-10-27",
                              holdings=holdings, cash=CASH)
    closes = write_price_book(tmp_path / "closes.parquet", universe, last_session="2026-10-27",
                              overlay={c: p for c, _, p in holdings})
    features = tmp_path / "features"
    write_feature_set(features, universe, dates=[trade_date])
    return dict(trade_date=trade_date, datapack=datapack, closes=closes, features=features, out=tmp_path / "runs")


def run(case, **overrides):
    from fundsys.allocation import TopNEqualWeightAllocator
    from fundsys.pipeline import run_daily
    from fundsys.ranking import WeightedZScoreRanker

    args = dict(trade_date=case["trade_date"], team_id=TEAM, datapack_path=case["datapack"],
                features_dir=case["features"], closes_path=case["closes"], out_dir=case["out"],
                ranker=WeightedZScoreRanker({"demo.score": 1.0}), allocator=TopNEqualWeightAllocator(),
                clock=lambda: f"{case['trade_date']}T07:00:00+08:00")
    args.update(overrides)
    return run_daily(**args)

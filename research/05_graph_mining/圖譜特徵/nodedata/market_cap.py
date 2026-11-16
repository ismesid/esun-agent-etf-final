"""Monthly market capitalisation of every listed Taiwan stock: close x shares outstanding on the last trading
day of each month. M3 rebuilds the stock pool each month by the market cap known at the time (using today's
150 for the whole backtest would add survivorship bias).

    py -3.14 -m nodedata.market_cap 2008-01-01 2024-12-31

Writes 圖譜資料/raw/nodedata/market/market_cap_monthly.parquet (month-end trading date x ticker, TWD) and
trading_days.csv. Both inputs are published after the close, so a month-end value is usable from the next
trading day. TWSE share counts lag ex-rights dates by weeks, so caps right after a stock dividend are low.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from .joyce import HttpClient
from .tw import tw_daily, tw_shares, tw_trading_days

RAW = Path(__file__).resolve().parents[2] / "圖譜資料" / "raw" / "nodedata"


def main(start: str, end: str) -> None:
    http = HttpClient(RAW / "http", interval=2)
    days = tw_trading_days(start, end, http)
    month_end = pd.Series(days, index=days).groupby(days.to_period("M")).max()
    ends = pd.DatetimeIndex(month_end.values)
    close = tw_daily(ends, None, http, "close")
    shares = tw_shares(ends, http).reindex(index=close.index, columns=close.columns)
    cap = close * shares
    out = RAW / "market"
    out.mkdir(parents=True, exist_ok=True)
    cap.to_parquet(out / "market_cap_monthly.parquet")
    pd.Series(days, name="date").to_csv(out / "trading_days.csv", index=False)
    print(f"{len(days)} trading days; {len(ends)} month ends; {cap.notna().sum(axis=1).median():.0f} stocks with a cap per month")


if __name__ == "__main__":
    main(*sys.argv[1:3])

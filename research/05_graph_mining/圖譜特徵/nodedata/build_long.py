"""Residual-return panel on the whole 2013-2024 development period, for the pre-registered graph test
(圖譜特徵/預登記_圖特徵檢定_v1.md).

    py -3.14 -m nodedata.build_long 2012-07-01 2024-12-31

Same definitions as nodedata.build (section 2.2 of 圖探勘交付文件): daily total-return proxy, minus beta x market
return with beta from the previous 120 sessions (no intercept), carried to the first Taiwan decision date after
the session. Differences, all decided before any IC was computed:

- Taiwan stocks: every 4-digit ticker in the full-market TWSE/TPEx snapshots (not only the nodes in node_sources),
  so neighbours that nodes.csv does not list still get a value. Market return = the official total-return index
  of the stock's board (TWSE MFI94U or TPEx ROE), the choice recorded in 圖探勘交付文件 section 2.2.
- A Taiwan daily return with |r| > 0.15 is set to NaN. The daily limit is 10% (7% before 2015-06-01), so larger
  moves are listing days, capital reductions or ex-rights events the tables miss, not price changes.
- Foreign nodes: Yahoo adjusted closes of the nodes with price_source yahoo in ref/node_sources.csv, residual on the
  local index of nodes.build.INDEX; proxy nodes copy their parent.
- Revenue is not built here (the test uses residual returns only).

Outputs in 圖譜資料/raw/nodedata/values_long/: residual_return.parquet, label_h5.parquet (150, average price
to average price over 5 sessions, dividends added back), adj_close.parquet (150), meta.json (counts and hashes).
Never reads data after 2024-12-31 (final-review window).
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from .build import INDEX, suffix
from .foreign import yahoo_daily
from .joyce import HttpClient, ProviderError, TPExProvider, TWSEProvider
from .tw import tw_ex_rights, tw_return_indices
from .values import adj_returns, adjustment_factor, avgprice_label, market_residual, to_decision_dates, tw_returns

DATA = Path(__file__).resolve().parents[2] / "圖譜資料"
RAW = DATA / "raw" / "nodedata"
OUT = RAW / "values_long"
FREEZE = pd.Timestamp("2024-12-31")
JUMP = 0.15
WINDOW = 120
STOCK = re.compile(r"\d{4}")


def snapshots(days, client):
    """close and vwap wide frames (date x 4-digit ticker) from the archived full-market snapshots, plus the board
    ('TWSE'/'TPEx') each ticker was first seen on. Reads the archive; a missing day raises ProviderError."""
    rows, board = [], {}
    for k, d in enumerate(pd.DatetimeIndex(days).strftime("%Y-%m-%d")):
        for name, P in (("TWSE", TWSEProvider), ("TPEx", TPExProvider)):
            for r in P(client).snapshot(d):
                if STOCK.fullmatch(r["ticker"]):
                    rows.append((r["trade_date"], r["ticker"], r["close"], r["vwap"]))
                    board.setdefault(r["ticker"], name)
        if k % 250 == 0:
            print(f"  snapshots {d} {k + 1}/{len(days)}", flush=True)
    df = pd.DataFrame(rows, columns=["date", "ticker", "close", "vwap"])
    df["date"] = pd.to_datetime(df["date"])
    for c in ("close", "vwap"):
        df[c] = pd.to_numeric(df[c], errors="coerce").where(lambda v: v > 0)
    wide = lambda c: df.pivot_table(index="date", columns="ticker", values=c, aggfunc="last", dropna=False)  # noqa: E731
    return wide("close"), wide("vwap"), board


def main(start: str, end: str) -> None:
    if pd.Timestamp(end) > FREEZE:
        raise SystemExit(f"end {end} is after {FREEZE.date()}: final-review window, not read")
    client = HttpClient(RAW / "http", interval=2)
    src = pd.read_csv(DATA / "ref" / "node_sources.csv", dtype=str, keep_default_na=False)
    t0 = sorted(src.loc[src["category"] == "T0_150", "node_id"])
    log: list[tuple[str, str]] = []

    print("Taiwan snapshots", flush=True)
    close, vwap, board = snapshots(pd.bdate_range(start, end), client)
    close, vwap = close.dropna(how="all"), vwap.reindex(close.dropna(how="all").index)
    decisions = close.index
    ex = tw_ex_rights(start, end, client)
    ret = tw_returns(close, ex)
    raw_jumps = int((ret.abs() > JUMP).sum().sum())
    ret = ret.where(ret.abs() <= JUMP)
    print(f"  {len(decisions)} trading days, {close.shape[1]} tickers, {raw_jumps} returns with |r|>{JUMP} set to NaN", flush=True)

    idx = tw_return_indices(start, end, client).reindex(decisions)
    idx_ret = idx / idx.shift(1) - 1
    sessions = {}
    for mk in ("TWSE", "TPEx"):
        cols = [c for c in ret.columns if board.get(c) == mk]
        sessions[f"TW_{mk}"] = market_residual(ret[cols], idx_ret[mk], WINDOW)

    # foreign nodes: same index map and calendar logic as nodedata.build
    fy = src[src["price_source"] == "yahoo"]
    for index, symbols in fy.groupby(fy["price_symbol"].map(lambda s: INDEX.get(suffix(s), "none")))["price_symbol"]:
        cols = {}
        for s in symbols:
            try:
                px = yahoo_daily(s, start, end, client)
                cols[s] = adj_returns(px[["adjclose"]])["adjclose"]
            except ProviderError as e:
                log.append((s, f"yahoo: {e}"))
        if not cols:
            continue
        panel = pd.DataFrame(cols).sort_index()
        try:
            m = adj_returns(yahoo_daily(index, start, end, client)[["adjclose"]])["adjclose"] if index != "none" else None
        except ProviderError as e:
            m = None
            log.append((index, f"index unavailable ({e}); raw returns used"))
        if m is None or m.dropna().empty:
            log += [(s, f"no usable index {index}; raw returns used") for s in cols]
            sessions[index] = panel
        else:
            sessions[index] = market_residual(panel, m, WINDOW)
        print(f"  foreign {index}: {len(cols)}/{len(symbols)} symbols", flush=True)
    by_symbol = pd.concat([to_decision_dates(s, decisions) for s in sessions.values()], axis=1)
    by_symbol = by_symbol.loc[:, ~by_symbol.columns.duplicated()]

    # node ids: Taiwan tickers are their own ids; foreign nodes through price_symbol; proxies copy the parent
    values = {c: by_symbol[c] for c in close.columns if c in by_symbol}
    for r in src.itertuples():
        if r.price_source == "yahoo" and r.price_symbol in by_symbol:
            values[r.node_id] = by_symbol[r.price_symbol]
    for r in src[src["proxy_parent"] != ""].itertuples():
        if r.node_id not in values and r.proxy_parent in values:
            values[r.node_id] = values[r.proxy_parent]
    R = pd.DataFrame(values, index=decisions)
    R = R.loc[:, R.notna().any()]

    # labels for the 150: average price to average price over 5 sessions, dividends added back
    # some of the 150 listed after 2024-12-31 and have no row in the snapshots: their columns stay all-NaN
    ex_t0 = ex[ex["ticker"].isin(t0)]
    close150, vwap150 = close.reindex(columns=t0), vwap.reindex(columns=t0)
    factor = adjustment_factor(close150, ex_t0)
    label5 = avgprice_label(vwap150, factor, 5)
    adjc = close150 * factor
    log += [(t, "not in 2012-07..2024-12 snapshots (listed later): no node value, no label") for t in t0 if t not in close.columns]

    OUT.mkdir(parents=True, exist_ok=True)
    R.to_parquet(OUT / "residual_return.parquet")
    label5.to_parquet(OUT / "label_h5.parquet")
    adjc.to_parquet(OUT / "adj_close.parquet")
    meta = dict(start=start, end=end, decisions=len(decisions), first=str(decisions[0].date()), last=str(decisions[-1].date()),
                nodes=R.shape[1], tw_tickers=int(close.shape[1]), jump_returns_set_nan=raw_jumps, jump_threshold=JUMP, beta_window=WINDOW,
                problems=len(log),
                sha256={p: hashlib.sha256((OUT / p).read_bytes()).hexdigest() for p in
                        ("residual_return.parquet", "label_h5.parquet", "adj_close.parquet")})
    (OUT / "meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
    pd.DataFrame(log, columns=["id", "problem"]).to_csv(OUT / "problems.csv", index=False, encoding="utf-8")
    print(json.dumps({k: v for k, v in meta.items() if k != "sha256"}, ensure_ascii=False))


if __name__ == "__main__":
    main(*sys.argv[1:3])

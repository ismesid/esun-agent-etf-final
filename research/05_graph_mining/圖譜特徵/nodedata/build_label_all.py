"""5-session average-price label for every Taiwan ticker (v2 widens the tested stocks beyond the 150).

`build_long` writes label_h5.parquet for the 150 only. This replays the same Taiwan part of that build from the archived
HTTP responses (no network: a cache miss raises) and keeps all tickers: same snapshots, same ex-rights table, same
`adjustment_factor` and `avgprice_label`. The 150 columns must equal label_h5.parquet; the check below fails otherwise.
It never writes the frozen files of build_long.

    py -3.14 -X utf8 -m nodedata.build_label_all          (from 圖譜特徵/) -> values_long/label_h5_all.parquet
"""
from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd

from .build_long import FREEZE, OUT, RAW, DATA, snapshots
from .joyce import HttpClient
from .tw import tw_ex_rights
from .values import adjustment_factor, avgprice_label

START, END = "2012-07-01", "2024-12-31"


def main() -> None:
    assert pd.Timestamp(END) <= FREEZE
    client = HttpClient(RAW / "http", interval=0, max_retries=0)

    def no_network(*a, **k):
        raise SystemExit("cache miss: this replay must not fetch anything")
    client.session.get = no_network

    # one calendar year at a time: a single pivot over all 3,262 days needed ~17 GB (python tuples for 6.5 M rows)
    days = pd.bdate_range(START, END)
    parts = [snapshots(days[days.year == y], client)[:2] for y in sorted(set(days.year))]
    close = pd.concat([p[0] for p in parts]).sort_index()
    vwap = pd.concat([p[1] for p in parts]).sort_index()
    close, vwap = close.dropna(how="all"), vwap.reindex(close.dropna(how="all").index)
    ex = tw_ex_rights(START, END, client)
    label = avgprice_label(vwap, adjustment_factor(close, ex), 5)

    old = pd.read_parquet(OUT / "label_h5.parquet")
    src = pd.read_csv(DATA / "ref" / "node_sources.csv", dtype=str, keep_default_na=False)
    t0 = [t for t in sorted(src.loc[src["category"] == "T0_150", "node_id"]) if t in label.columns]
    a, b = label.loc[old.index, t0], old[t0]
    both = a.notna() & b.notna()
    assert (a.notna() == b.notna()).all().all(), "missing-value pattern of the 150 differs from label_h5.parquet"
    assert np.allclose(a.to_numpy()[both.to_numpy()], b.to_numpy()[both.to_numpy()], rtol=0, atol=1e-12), "values differ"
    print(f"150 check passed on {len(t0)} columns, {int(both.sum().sum())} cells")

    path = OUT / "label_h5_all.parquet"
    label.to_parquet(path)
    print(json.dumps(dict(shape=list(label.shape), sha256=hashlib.sha256(path.read_bytes()).hexdigest())))


if __name__ == "__main__":
    main()

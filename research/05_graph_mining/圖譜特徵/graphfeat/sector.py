"""Market-wide industry classification and the controls built on it (預登記_圖特徵檢定_v2.md).

v1's `sector_r1` averaged only the *other T0* stocks of a sector. A neighbour feature whose neighbours are spread over
the whole market (tech_peer) is then not controlled for the momentum of the whole industry. Here the control is the mean
residual return of every *other* stock of the same industry in the market.

Industry code = the two-digit 產業別 of the TWSE (`t187ap03_L`, 上市) and TPEx (`t187ap03_O`, 上櫃) company master
files; both boards use the same code table (2330 and the TPEx semiconductors 3105/5347/6488 are all '24').
The files are a snapshot of 2026-10-13: only companies listed today have a code, and it is applied to 2013 as is.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd


def load_industry(twse: Path, tpex: Path) -> dict[str, str]:
    """{4-digit code: two-digit industry code} from the two company master files. A code on both boards is an error."""
    out: dict[str, str] = {}
    for path, code_key, ind_key in ((twse, "公司代號", "產業別"), (tpex, "SecuritiesCompanyCode", "SecuritiesIndustryCode")):
        for row in json.loads(Path(path).read_text(encoding="utf-8")):
            code, ind = row[code_key].strip(), row[ind_key].strip()
            if not (code and ind):
                continue
            if code in out:
                raise ValueError(f"{code} appears on both boards")
            out[code] = ind
    return out


def sector_peer_mean_all(r1: pd.DataFrame, sector: dict[str, str]) -> pd.DataFrame:
    """Per date and stock: mean of r1 over the *other* stocks of the same industry that have a value that day.

    A stock that is alone in its industry that day (or whose industry has no other stock at all) takes the median of
    the computed controls of that day. A stock without an industry code stays NaN: it is left out of the regression
    rather than given an invented control. Stocks without a code are also left out of every industry mean."""
    out = pd.DataFrame(np.nan, index=r1.index, columns=r1.columns)
    coded = [c for c in r1.columns if sector.get(c)]
    for s in sorted({sector[c] for c in coded}):
        cols = [c for c in coded if sector[c] == s]
        if len(cols) < 2:
            continue
        sub = r1[cols].to_numpy(float)
        seen = ~np.isnan(sub)
        tot = np.where(seen, sub, 0.0).sum(axis=1, keepdims=True)
        cnt = seen.sum(axis=1, keepdims=True)
        n = cnt - seen
        with np.errstate(invalid="ignore", divide="ignore"):
            out[cols] = np.where(n > 0, (tot - np.where(seen, sub, 0.0)) / n, np.nan)
    med = out[coded].median(axis=1)
    out[coded] = out[coded].apply(lambda col: col.fillna(med))
    return out


def cross_sector(edges: pd.DataFrame, sector: dict[str, str]) -> pd.DataFrame:
    """Edges whose two ends both have an industry code and the codes differ."""
    a, b = edges["src"].map(sector), edges["dst"].map(sector)
    return edges.loc[a.notna() & b.notna() & (a != b)].reset_index(drop=True)

"""Graph factors for remediation_v1's walk-forward (預登記_圖因子walkforward_v1.md): tech_peer, group_peer and
supply_down_r5 on the 260 codes of the point-in-time pool (official 150 + the 110 extra codes of the TEJ export),
with the date moved to remediation_v1's convention.

    py -3.14 -X utf8 export_wf_factors.py          (from 圖譜特徵/)

Definitions are the tested ones (圖探勘交付文件 section 3, same code as section 6): equal-weight mean of the
neighbours' residual returns over the edges active on decision date t (valid_from < t <= valid_to); tech_peer and
supply_down drop same-group neighbours; supply_down_r5 sums the last 5 decision dates (at least 4 with a value).
Edges = integration_v2 (its tech_peer and same_group rows are identical to integration v1, which the v2 test used).

Dates: our row t uses sessions before t and is traded at t's average price. remediation_v1's predictors are keyed by
d with the label starting at d+1, so the row goes to d = the trading day before t (asof_date). Nothing after
2024-12-31 is read (the final-review window stays closed). Reads frozen files only; writes outputs/.

Outputs (outputs/):
    graph_factors_wf_v1.parquet   long: asof_date, trade_date, code, in_official150, <factor>, n_<factor>
                                  (n_ = neighbours with a value that day; rows where all three factors are NaN dropped)
    graph_factors_wf_v1_coverage.csv   per year and group (official150 / extra110): mean daily share with a value
    graph_factors_wf_v1_meta.json      input and output sha256, counts
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from graphfeat.family import build_operator, load_edges_all, select

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "圖譜資料"
EXTRA = HERE.parent / "隊友給的資料" / "tej_export" / "extra_codes_110.txt"
OUT = HERE / "outputs"
END = pd.Timestamp("2024-12-31")
FACTORS = {  # name -> (relation, direction, drop same-group neighbours, rolling window)
    "tech_peer": ("tech_peer", "both", True, 1),
    "group_peer": ("same_group", "both", False, 1),
    "supply_down_r5": ("supplier_of", "down", True, 5),
}


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def roll(R: pd.DataFrame, w: int) -> pd.DataFrame:
    return R if w == 1 else R.rolling(w, min_periods=4).sum()


def with_value(op, X: np.ndarray) -> pd.DataFrame:
    """Neighbours that have a value on each date (the denominator of the equal-weight mean)."""
    seen = (~np.isnan(X)).astype(float)
    out = np.zeros((len(X), len(op.tradable)))
    for k, A in enumerate(op.mats):
        if A is not None:
            out[k] = A @ seen[k]
    return pd.DataFrame(out, index=op.dates, columns=op.tradable)


def factors(E: pd.DataFrame, R: pd.DataFrame, codes: list) -> dict:
    grp = select(E, relation="same_group")
    out = {}
    for name, (rel, direction, excl, w) in FACTORS.items():
        op = build_operator(select(E, relation=rel), R.index, codes, list(R.columns), direction=direction,
                            exclude=grp if excl else None)
        X = roll(R, w).to_numpy(float)
        out[name] = (op.apply(X), with_value(op, X))
    return out


def to_long(feats: dict, official: set) -> pd.DataFrame:
    """Wide (t x code) per factor -> long rows keyed by asof_date = previous trading day of t."""
    first = next(iter(feats.values()))[0]
    t = first.index
    asof = pd.Series(t[:-1], index=t[1:])  # the first t has no previous trading day in the panel and is dropped
    parts = []
    for name, (f, n) in feats.items():
        s = f.loc[asof.index].stack(future_stack=True).rename(name)
        c = n.loc[asof.index].stack(future_stack=True).rename("n_" + name)
        parts += [s, c]
    df = pd.concat(parts, axis=1)
    df.index.names = ["trade_date", "code"]
    df = df.reset_index()
    df.insert(0, "asof_date", df["trade_date"].map(asof))
    df.insert(3, "in_official150", df["code"].isin(official))
    keep = df[list(feats)].notna().any(axis=1)
    for name in feats:
        df["n_" + name] = df["n_" + name].astype("int32")
    return df.loc[keep].reset_index(drop=True)


def coverage(feats: dict, official: set, listed: pd.DataFrame) -> pd.DataFrame:
    """Share of listed codes (residual return present) with a factor value, averaged over days, per year and group."""
    rows = []
    for name, (f, _) in feats.items():
        has = f.notna() & listed
        for grp, cols in (("official150", [c for c in f.columns if c in official]),
                          ("extra110", [c for c in f.columns if c not in official])):
            share = has[cols].sum(axis=1) / listed[cols].sum(axis=1).replace(0, np.nan)
            cnt = has[cols].sum(axis=1)
            for y, g in share.groupby(share.index.year):
                rows.append(dict(factor=name, group=grp, year=y, mean_share=round(g.mean(), 4),
                                 mean_count=round(cnt[g.index].mean(), 2)))
    return pd.DataFrame(rows)


def main() -> None:
    src = pd.read_csv(DATA / "ref" / "node_sources.csv", dtype=str, keep_default_na=False)
    official = set(src.loc[src["category"] == "T0_150", "node_id"])
    extra = [c.strip() for c in EXTRA.read_text(encoding="utf-8").split() if c.strip()]
    assert len(official) == 150 and len(extra) == 110 and not official & set(extra)
    codes = sorted(official) + sorted(extra)

    paths = {"edges_all.csv (v2)": DATA / "integration_v2" / "edges_all.csv",
             "residual_return.parquet": DATA / "raw" / "nodedata" / "values_long" / "residual_return.parquet",
             "node_sources.csv": DATA / "ref" / "node_sources.csv", "extra_codes_110.txt": EXTRA}
    R = pd.read_parquet(paths["residual_return.parquet"])
    assert R.index.max() <= END, "residual panel reaches the final-review window"
    missing = [c for c in codes if c not in R.columns]
    E = load_edges_all(paths["edges_all.csv (v2)"])

    feats = factors(E, R, codes)
    listed = R.reindex(columns=codes).notna().rolling(20, min_periods=1).max().astype(bool)  # traded in the last 20 days
    long = to_long(feats, official)
    cov = coverage(feats, official, listed)

    OUT.mkdir(exist_ok=True)
    pq, cv = OUT / "graph_factors_wf_v1.parquet", OUT / "graph_factors_wf_v1_coverage.csv"
    long.to_parquet(pq, index=False)
    cov.to_csv(cv, index=False, encoding="utf-8-sig")
    window = (R.index >= "2013-01-02") & (R.index <= END)
    check = {name: round(float(f.loc[window, sorted(official)].notna().sum(axis=1).mean()), 1) for name, (f, _) in feats.items()}
    meta = dict(inputs={k: sha(p) for k, p in paths.items()}, outputs={pq.name: sha(pq), cv.name: sha(cv)},
                codes=len(codes), codes_without_residual=missing, rows=len(long),
                asof_range=[str(long["asof_date"].min().date()), str(long["asof_date"].max().date())],
                mean_daily_count_official150_2013_2024=check,
                note="no label or return of the focal stock is read; nothing after 2024-12-31")
    (OUT / "graph_factors_wf_v1_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False, indent=1))
    print(cov.pivot_table(index=["factor", "group"], columns="year", values="mean_count").to_string())


if __name__ == "__main__":
    main()

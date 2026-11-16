"""10-day versions of the three graph factors for the second walk-forward (預登記_圖因子walkforward_v2.md).

    py -3.14 -X utf8 export_wf_factors_v2.py          (from 圖譜特徵/)

Same as export_wf_factors.py (same edges, panel, codes, date shift, nothing after 2024-12-31, no label read), except
that every factor uses the neighbours' residual return summed over the last 10 decision dates (at least 8 with a
value; 80%, the rule r5 uses with 4 of 5). Writes outputs/graph_factors_wf_v2_r10.parquet (+ _meta.json).
"""
from __future__ import annotations

import json

import pandas as pd

import export_wf_factors as V1

V1.FACTORS = {  # name -> (relation, direction, drop same-group neighbours, window)
    "tech_peer_r10": ("tech_peer", "both", True, 10),
    "group_peer_r10": ("same_group", "both", False, 10),
    "supply_down_r10": ("supplier_of", "down", True, 10),
}
_roll = V1.roll
V1.roll = lambda R, w: R.rolling(w, min_periods=8).sum() if w == 10 else _roll(R, w)


def main() -> None:
    src = pd.read_csv(V1.DATA / "ref" / "node_sources.csv", dtype=str, keep_default_na=False)
    official = set(src.loc[src["category"] == "T0_150", "node_id"])
    extra = [c.strip() for c in V1.EXTRA.read_text(encoding="utf-8").split() if c.strip()]
    codes = sorted(official) + sorted(extra)
    paths = {"edges_all.csv (v2)": V1.DATA / "integration_v2" / "edges_all.csv",
             "residual_return.parquet": V1.DATA / "raw" / "nodedata" / "values_long" / "residual_return.parquet"}
    R = pd.read_parquet(paths["residual_return.parquet"])
    assert R.index.max() <= V1.END
    feats = V1.factors(V1.load_edges_all(paths["edges_all.csv (v2)"]), R, codes)
    long = V1.to_long(feats, official)
    out = V1.OUT / "graph_factors_wf_v2_r10.parquet"
    long.to_parquet(out, index=False)
    window = (R.index >= "2013-01-02") & (R.index <= V1.END)
    meta = dict(inputs={k: V1.sha(p) for k, p in paths.items()}, output=V1.sha(out), rows=len(long),
                mean_daily_count_official150_2013_2024={n: round(float(f.loc[window, sorted(official)].notna().sum(axis=1).mean()), 1)
                                                         for n, (f, _) in feats.items()})
    (V1.OUT / "graph_factors_wf_v2_r10_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

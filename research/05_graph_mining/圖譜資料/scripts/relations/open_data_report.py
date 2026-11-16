"""Coverage report and spot-check sample for relations/open_data/edges.csv.

Coverage: a T0 stock counts as covered in month m when (a) it has a price itself that month (monthly market
cap present in raw/nodedata/market/market_cap_monthly.parquet) and (b) it has at least one io_link or tech_peer
edge valid at the month-end (valid_from < m <= valid_to, or valid_to empty) whose other end also has a market
cap that month (= has a price).  A stock is covered in year Y if covered in at least one month of Y (the
December figure is also reported).  The denominator of every year is "T0 stocks with a price in that year".
"Originally zero-edge" = T0 stocks that appear in no row of the main edges.csv (supplier_of).

Spot check: 20 stocks, stratified (the strata the team cares about: financial holdings, telecom, shipping and
airlines, food and convenience retail, the named tech stocks) plus random others; every neighbour valid on
2024-12-31 is listed (spot_check.csv).  The verdicts (spot_check_verdict.csv) are judged by hand.

Outputs: relations/open_data/coverage_by_year.csv, coverage_t0.csv, spot_check.csv
Usage:  python -I scripts/relations/open_data_report.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from open_data_common import OUT, ROOT, log  # noqa: E402

YEARS = range(2013, 2025)
SEED = 20261016
LATEST = pd.Timestamp("2026-10-16")
# spot-check strata: (label, candidate codes, how many)
STRATA = [
    ("金控／銀行", ["2881", "2882", "2883", "2884", "2885", "2886", "2887", "2890", "2891", "2892", "5880", "2880",
                  "2801", "2834", "2812", "5876"], 4),
    ("電信", ["2412", "3045", "4904"], 2),
    ("航運／航空", ["2603", "2609", "2615", "2610", "2618"], 3),
    ("食品／通路", ["1216", "2912", "5903", "4123", "6919"], 2),
    ("指定科技股", ["3008", "2408", "2344", "2337", "3105", "3529"], 4),
]
N_RANDOM = 5


def main():
    nodes = pd.read_csv(ROOT / "nodes.csv", dtype=str, keep_default_na=False)
    t0 = nodes.loc[nodes["graph_tier"] == "T0", ["node_id", "name"]]
    main_edges = pd.read_csv(ROOT / "edges.csv", dtype=str, keep_default_na=False)
    in_main = set(main_edges["src"]) | set(main_edges["dst"])
    zero = set(t0["node_id"]) - in_main
    e = pd.read_csv(OUT / "edges.csv", dtype=str, keep_default_na=False)
    mc = pd.read_parquet(ROOT / "raw" / "nodedata" / "market" / "market_cap_monthly.parquet")
    names = dict(zip(e["src"], e["src_raw"])) | dict(zip(e["dst"], e["dst_raw"])) | dict(zip(t0["node_id"], t0["name"]))
    # both orientations: focal -> neighbour
    a = e[["src", "dst", "relation", "valid_from", "valid_to", "weight", "period"]].rename(
        columns={"src": "focal", "dst": "nb"})
    b = e[["dst", "src", "relation", "valid_from", "valid_to", "weight", "period"]].rename(
        columns={"dst": "focal", "src": "nb"})
    ab = pd.concat([a.assign(side="as_src"), b.assign(side="as_dst")], ignore_index=True)
    ab = ab[ab["focal"].isin(t0["node_id"])]
    vf = pd.to_datetime(ab["valid_from"])
    vt = pd.to_datetime(ab["valid_to"].replace("", "2099-12-31"))
    months = [m for m in mc.index if m.year in YEARS]
    codes = sorted(t0["node_id"])
    has_px = lambda c, m: c in mc.columns and pd.notna(mc.at[m, c])  # noqa: E731
    priced = pd.DataFrame({c: [has_px(c, m) for m in months] for c in codes}, index=months)
    cov = {rel: pd.DataFrame(False, index=months, columns=codes) for rel in ("io_link", "tech_peer", "any")}
    nbcount = pd.DataFrame(0, index=months, columns=codes)
    for m in months:
        live = ab[(vf < m) & (vt >= m)]
        live = live[live["nb"].map(lambda c: has_px(c, m))]   # neighbour has a price
        for rel in ("io_link", "tech_peer"):
            hit = set(live.loc[live["relation"] == rel, "focal"])
            cov[rel].loc[m, list(hit)] = True
        cnt = live.drop_duplicates(["focal", "nb"]).groupby("focal").size()
        nbcount.loc[m, cnt.index] = cnt.values
    for rel in ("io_link", "tech_peer"):
        cov[rel] &= priced          # the stock itself must have a price
    cov["any"] = cov["io_link"] | cov["tech_peer"]
    nbcount = nbcount.where(priced, 0)
    rows = []
    for y in YEARS:
        ms = [m for m in months if m.year == y]
        dec = max(ms)
        px_y = priced.loc[ms].any()
        r = {"year": y, "t0_with_price": int(px_y.sum()),
             "zero83_with_price": int(px_y[list(zero)].sum())}
        for rel in ("io_link", "tech_peer", "any"):
            yr = cov[rel].loc[ms].any()
            r[f"{rel}_covered"] = int(yr.sum())
            r[f"{rel}_covered_dec"] = int(cov[rel].loc[dec].sum())
            r[f"{rel}_zero83_covered"] = int(yr[list(zero)].sum())
        r["t0_uncovered"] = r["t0_with_price"] - r["any_covered"]
        r["median_priced_neighbours_dec"] = float(np.median(nbcount.loc[dec][cov["any"].loc[dec]])) \
            if cov["any"].loc[dec].any() else 0
        rows.append(r)
    by_year = pd.DataFrame(rows)
    by_year.to_csv(OUT / "coverage_by_year.csv", index=False)
    per = []
    last = max(months)
    when = pd.Timestamp("2024-12-31")
    live_d = ab[(vf < when) & (vt >= when)]
    live_n = ab[(vf < LATEST) & (vt >= LATEST)]
    for c, nm in t0.itertuples(index=False):
        px_years = sorted({m.year for m in months if priced.at[m, c]})
        cov_years = sorted({m.year for m in months if cov["any"].at[m, c]})
        lk = live_d[(live_d["focal"] == c) & live_d["nb"].map(lambda x: has_px(x, last))]
        txt = []
        for rel, lab in (("io_link", "io"), ("tech_peer", "tech")):
            q = lk[lk["relation"] == rel].copy()
            q["w"] = q["weight"].astype(float)
            for nb, w in q.sort_values("w", ascending=False).drop_duplicates("nb")[["nb", "w"]].itertuples(index=False):
                txt.append(f"{lab}:{nb}{names.get(nb, '')}")
        per.append({"node_id": c, "name": nm, "originally_zero_edge": "Y" if c in zero else "N",
                    "years_with_price_2013_2024": len(px_years),
                    "first_priced_year": px_years[0] if px_years else "",
                    "years_covered": len(cov_years),
                    "first_covered_year": cov_years[0] if cov_years else "",
                    "uncovered_priced_years": ",".join(str(y) for y in px_years if y not in cov_years),
                    "io_link_dec2024": "Y" if cov["io_link"].at[last, c] else "N",
                    "tech_peer_dec2024": "Y" if cov["tech_peer"].at[last, c] else "N",
                    "priced_neighbours_dec2024": int(nbcount.at[last, c]),
                    "live_edges_2026_10_16": int(len(live_n[live_n["focal"] == c].drop_duplicates("nb"))),
                    "ever_any_open_data_edge": "Y" if c in set(ab["focal"]) else "N",
                    "neighbours_dec2024": "；".join(txt)})
    per = pd.DataFrame(per)
    per.to_csv(OUT / "coverage_t0.csv", index=False)
    # stratified spot check, neighbours valid at 2024-12-31
    rng = np.random.default_rng(SEED)
    pick, stratum = [], {}
    for lab, cand, k in STRATA:
        cand = [c for c in cand if c in set(per["node_id"]) and c not in pick]
        for c in rng.choice(cand, size=min(k, len(cand)), replace=False):
            pick.append(str(c))
            stratum[str(c)] = lab
    rest = sorted(set(ab["focal"]) - set(pick))
    for c in rng.choice(rest, size=N_RANDOM, replace=False):
        pick.append(str(c))
        stratum[str(c)] = "隨機（原本零邊）" if c in zero else "隨機"
    live = live_d[live_d["focal"].isin(pick)]
    sc = live.assign(focal_name=live["focal"].map(names), nb_name=live["nb"].map(names),
                     stratum=live["focal"].map(stratum),
                     nb_has_price_2024_12=live["nb"].map(lambda x: "Y" if has_px(x, last) else "N"))
    sc = sc.assign(weight=sc["weight"].astype(float)).sort_values(
        ["focal", "relation", "side", "weight"], ascending=[True, True, True, False])
    sc[["stratum", "focal", "focal_name", "relation", "side", "nb", "nb_name", "weight", "period",
        "nb_has_price_2024_12"]].to_csv(OUT / "spot_check.csv", index=False)
    log("coverage_by_year:\n" + by_year.to_string(index=False))
    z = per[per["originally_zero_edge"] == "Y"]
    log(f"originally zero-edge T0: {len(zero)}; with a covered year 2013-2024: {int((z['years_covered'] > 0).sum())}; "
        f"with no price at all 2013-2024: {int((z['years_with_price_2013_2024'] == 0).sum())}")
    never = per[(per["years_with_price_2013_2024"] > 0) & (per["years_covered"] == 0)]
    log("priced but never covered: " + ", ".join(never["node_id"] + never["name"]))
    part = per[(per["years_with_price_2013_2024"] > 0) & (per["uncovered_priced_years"] != "") & (per["years_covered"] > 0)]
    log("partly covered (priced years without a neighbour): " + "; ".join(
        part["node_id"] + part["name"] + "[" + part["uncovered_priced_years"] + "]"))
    nopx = per[per["years_with_price_2013_2024"] == 0]
    log("no price in 2013-2024: " + ", ".join(nopx["node_id"] + nopx["name"]))
    log("spot-check sample: " + ", ".join(f"{c}({stratum[c]})" for c in pick))


if __name__ == "__main__":
    main()

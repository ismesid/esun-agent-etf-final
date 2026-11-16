"""Pre-registered test of the multi-relation graph on 2013-2024 (圖譜特徵/預登記_圖特徵檢定_v1.md).

Every choice that could be tuned is a constant in SPEC. The registration records the SHA-256 of this file, of
the graph files and of the value panels; the results file records the same hashes again, so a changed
constant or input is visible. Nothing here reads data after 2024-12-31.

    py -3.14 trial_long.py            -> 多關係圖檢定結果_v1.md, 多關係圖檢定結果_v1.json, 多關係圖檢定_月度斜率_v1.csv
    py -3.14 trial_long.py --synthetic  null world: iid noise instead of returns (checks the machinery; not a result)
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from graphfeat.evaluate import summarize
from graphfeat.family import attach_weights, build_operator, group_permutation, load_edges_all, select
from graphfeat.marginal import fm_slopes, summarize_slopes

HERE = Path(__file__).parent
DATA = HERE.parent / "圖譜資料"
VALUES = DATA / "raw" / "nodedata" / "values_long"

SPEC = dict(
    window=("2013-01-02", "2024-12-31"),
    half_split="2019-01-01",          # sub-periods for the sign check
    horizon=5,                        # label: average price to average price over 5 sessions (values_long/label_h5)
    min_n=15,                         # stocks needed on a date
    min_months=24,                    # fewer evaluable months -> "not evaluable", never counted as support
    controls=("own_r1", "own_r5", "own_r20", "sector_r1"),
    shuffles=100, seed=20261018,
    baseline_trials=37,               # 25 (graph features so far) + 12 (plan B), 圖探勘_多關係圖建置交接.md section 3
    alpha=0.05,
    # name -> edge selection (graphfeat.family.select), direction, weights, drop same-group neighbours, role
    tests=[
        dict(name="supply_down", edges=dict(relation="supplier_of"), direction="down", weights="equal", exclude_group=True, role="confirm"),
        dict(name="supply_up", edges=dict(relation="supplier_of"), direction="up", weights="equal", exclude_group=True, role="confirm"),
        dict(name="group_peer", edges=dict(relation="same_group"), direction="both", weights="equal", exclude_group=False, role="confirm"),
        dict(name="io_chain", edges=dict(relation="io_link"), direction="both", weights="equal", exclude_group=True, role="confirm"),
        dict(name="tech_peer", edges=dict(relation="tech_peer"), direction="both", weights="equal", exclude_group=True, role="confirm"),
        dict(name="text_peer", edges=dict(relation="text_peer"), direction="both", weights="equal", exclude_group=True, role="descriptive"),
        dict(name="supply_down_w", edges=dict(relation="supplier_of"), direction="down", weights="share", exclude_group=True, role="weights", vs="supply_down"),
        dict(name="supply_up_w", edges=dict(relation="supplier_of"), direction="up", weights="share", exclude_group=True, role="weights", vs="supply_up"),
    ],
)
FREEZE = pd.Timestamp("2024-12-31")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def inputs() -> dict:
    return {"trial_long.py": HERE / "trial_long.py",
            "graphfeat/family.py": HERE / "graphfeat" / "family.py", "graphfeat/marginal.py": HERE / "graphfeat" / "marginal.py",
            "graphfeat/evaluate.py": HERE / "graphfeat" / "evaluate.py",
            "edges_all.csv": DATA / "integration" / "edges_all.csv", "edge_weights.csv": DATA / "integration" / "edge_weights.csv",
            "residual_return.parquet": VALUES / "residual_return.parquet", "label_h5.parquet": VALUES / "label_h5.parquet",
            "sector": DATA / "relations" / "open_data" / "company_sector.csv", "node_sources.csv": DATA / "ref" / "node_sources.csv"}


def sector_peer_mean(r1: pd.DataFrame, sector: dict) -> pd.DataFrame:
    """Mean of the other T0 stocks' r1 in the same sector; a stock with no sector peer takes that day's median."""
    out = pd.DataFrame(np.nan, index=r1.index, columns=r1.columns)
    for s in sorted({v for v in sector.values() if v}):
        cols = [c for c in r1.columns if sector.get(c) == s]
        if len(cols) < 2:
            continue
        sub = r1[cols]
        tot, cnt = sub.sum(axis=1, min_count=1), sub.notna().sum(axis=1)
        for c in cols:
            mine = sub[c]
            n = cnt - mine.notna().astype(int)
            out[c] = ((tot - mine.fillna(0.0)) / n.where(n > 0))
    return out.apply(lambda col: col.fillna(out.median(axis=1)))


def prepare(synthetic: bool):
    R = pd.read_parquet(VALUES / "residual_return.parquet")
    label = pd.read_parquet(VALUES / "label_h5.parquet")
    assert R.index.max() <= FREEZE and label.index.max() <= FREEZE, "panel reaches into the final-review window"
    src = pd.read_csv(DATA / "ref" / "node_sources.csv", dtype=str, keep_default_na=False)
    t0 = sorted(src.loc[src["category"] == "T0_150", "node_id"])
    if synthetic:
        rng = np.random.default_rng(SPEC["seed"])
        R = pd.DataFrame(rng.standard_normal(R.shape), index=R.index, columns=R.columns).where(R.notna())
        label = pd.DataFrame(rng.standard_normal(label.shape), index=label.index, columns=label.columns).where(label.notna())
    lo, hi = SPEC["window"]
    window = (R.index >= lo) & (R.index <= hi)
    sec = pd.read_csv(DATA / "relations" / "open_data" / "company_sector.csv", dtype=str, keep_default_na=False)
    sec = sec[(sec["sector_rank"] == "1") & (sec["io_vintage"] == "IO2021")]
    sector = dict(zip(sec["node_id"], sec["sector_110"]))
    r1 = R.reindex(columns=t0)  # a few of the 150 listed after 2024-12-31 and stay all-NaN
    controls = {"own_r1": r1, "own_r5": r1.rolling(5, min_periods=4).sum(), "own_r20": r1.rolling(20, min_periods=15).sum(),
                "sector_r1": sector_peer_mean(r1, {c: sector.get(c) for c in t0})}
    E = load_edges_all(DATA / "integration" / "edges_all.csv")
    E = attach_weights(E, pd.read_csv(DATA / "integration" / "edge_weights.csv", dtype=str, keep_default_na=False, encoding="utf-8-sig"))
    groups = dict(zip(src["node_id"], src["category"]))
    return R, label, t0, window, controls, E, groups


def monthly(series: pd.Series) -> pd.Series:
    x = series.dropna()
    return x.groupby(x.index.to_period("M")).mean()


def mean_t(m: pd.Series) -> dict:
    m = m.dropna()
    if len(m) < 3:
        return dict(mean=float("nan"), t=float("nan"), p=float("nan"), months=len(m), se=float("nan"))
    from scipy import stats
    se = m.std() / np.sqrt(len(m))
    t = m.mean() / se
    return dict(mean=float(m.mean()), t=float(t), p=float(2 * stats.t.sf(abs(t), len(m) - 1)), months=len(m), se=float(se))


def main(synthetic: bool = False) -> None:
    t_start = time.time()
    R, label, t0, window, controls, E, groups = prepare(synthetic)
    dates = R.index[window]
    Rw = R.loc[dates]
    X = Rw.to_numpy(float)
    ctl = [controls[c].loc[dates] for c in SPEC["controls"]]
    lab = label.reindex(index=dates, columns=t0)
    grp_edges = select(E, relation="same_group")
    rng = np.random.default_rng(SPEC["seed"])
    results, slopes_csv, month_series = {}, {}, {}
    for spec in SPEC["tests"]:
        sel = select(E, **spec["edges"])
        op = build_operator(sel, dates, t0, list(Rw.columns), direction=spec["direction"], weights=spec["weights"],
                            exclude=grp_edges if spec["exclude_group"] else None)
        feat = op.apply(X)
        res = fm_slopes(lab, feat, ctl, SPEC["min_n"])
        out = summarize_slopes(res)
        ms = monthly(res["slope"])
        month_series[spec["name"]] = ms
        half = pd.Timestamp(SPEC["half_split"]).to_period("M")
        out.update(mt=mean_t(ms), h1=float(ms[ms.index < half].mean()), h2=float(ms[ms.index >= half].mean()),
                   coverage=float(feat.notna().sum(axis=1).mean()), role=spec["role"], edges=int(len(sel)),
                   evaluable=bool(len(ms) >= SPEC["min_months"]), mde=float(2.8 * mean_t(ms)["se"]))
        if spec["role"] in ("confirm", "descriptive"):
            tn = []
            for _ in range(SPEC["shuffles"]):
                perm = group_permutation(Rw.columns, groups, rng)
                rp = fm_slopes(lab, op.apply(X[:, perm]), ctl, SPEC["min_n"])
                tn.append(summarize(rp["slope"])["t_month"])
            tn = np.asarray(tn, float)
            obs = out["t"]
            out["p_perm"] = float((1 + np.sum(np.abs(tn) >= abs(obs))) / (1 + len(tn)))
            out["null_t_sd"] = float(np.nanstd(tn))
        results[spec["name"]] = out
        slopes_csv[spec["name"]] = res["slope"]
        print(f"{spec['name']:14s} t={out['t']:+.2f} slope={out['slope']:+.4f} months={out['months']} cov={out['coverage']:.1f} "
              f"perm_p={out.get('p_perm', float('nan')):.3f}  [{time.time() - t_start:.0f}s]", flush=True)

    # weight arms: paired monthly difference against the equal-weight twin
    for spec in SPEC["tests"]:
        if spec["role"] == "weights":
            d = (month_series[spec["name"]] - month_series[spec["vs"]]).dropna()
            results[spec["name"]]["paired_vs_equal"] = mean_t(d)

    # decisions
    conf = [s["name"] for s in SPEC["tests"] if s["role"] == "confirm"]
    order = sorted(conf, key=lambda n: results[n]["p"] if results[n]["p"] == results[n]["p"] else 1.0)
    m, prev = len(order), 0.0
    for k, n in enumerate(order):
        p = results[n]["p"] if results[n]["p"] == results[n]["p"] else 1.0
        prev = max(prev, min(1.0, (m - k) * p))
        results[n]["p_holm"] = prev
    n_total = SPEC["baseline_trials"] + len(SPEC["tests"])
    for n in conf:
        r = results[n]
        r["pass_holm"] = bool(r["evaluable"] and r["p_holm"] < SPEC["alpha"] and r["slope"] > 0)
        r["pass_perm"] = bool(r.get("p_perm", 1.0) < SPEC["alpha"])
        r["pass_halves"] = bool(r["h1"] > 0 and r["h2"] > 0)
        r["useful"] = r["pass_holm"] and r["pass_perm"] and r["pass_halves"]
        r["pass_team_wide"] = bool(r["evaluable"] and r["p"] < SPEC["alpha"] / n_total)
    summary = dict(synthetic=synthetic, n_trials_total=n_total, team_threshold=SPEC["alpha"] / n_total,
                   graph_useful=any(results[n]["useful"] for n in conf),
                   supply_useful=any(results[n]["useful"] for n in ("supply_down", "supply_up")),
                   hashes={k: sha(p) for k, p in inputs().items()}, seconds=round(time.time() - t_start))
    tag = "_synthetic" if synthetic else ""
    (HERE / f"多關係圖檢定結果_v1{tag}.json").write_text(json.dumps({"summary": summary, "tests": results}, indent=1, ensure_ascii=False,
                                                              default=float), encoding="utf-8")
    pd.DataFrame(slopes_csv).to_csv(HERE / f"多關係圖檢定_每日斜率_v1{tag}.csv", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "hashes"}, ensure_ascii=False))


if __name__ == "__main__":
    syn = "--synthetic" in sys.argv
    if "--shuffles" in sys.argv:
        assert syn, "--shuffles only shortens the synthetic machinery check; the real run uses SPEC"
        SPEC["shuffles"] = int(sys.argv[sys.argv.index("--shuffles") + 1])
    main(synthetic=syn)

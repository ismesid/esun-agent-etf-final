"""Pre-registered v2 test: are tech_peer and group_peer more than industry momentum? (圖譜特徵/預登記_圖特徵檢定_v2.md)

Copy of the v1 design (trial_long.py, frozen) with one change in the controls: `sector_r1` (mean of the other T0 stocks of
the sector) is replaced by `sector_all_r1` (mean of every other stock of the industry in the market, graphfeat.sector).
Every choice that could be tuned is a constant in SPEC; the registration records the SHA-256 of this file and of its
inputs and the results file records them again. Nothing here reads data after 2024-12-31.

    py -3.14 trial_long_v2.py              -> 多關係圖檢定結果_v2.json, 多關係圖檢定_每日斜率_v2.csv
    py -3.14 trial_long_v2.py --synthetic  null world: iid noise instead of returns (checks the machinery; not a result)
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from graphfeat.evaluate import summarize
from graphfeat.family import build_operator, group_permutation, load_edges_all, select
from graphfeat.marginal import fm_slopes, summarize_slopes
from graphfeat.sector import cross_sector, load_industry, sector_peer_mean_all
from trial_long import mean_t, monthly, sha

HERE = Path(__file__).parent
DATA = HERE.parent / "圖譜資料"
VALUES = DATA / "raw" / "nodedata" / "values_long"
TWSE_INDUSTRY = DATA / "raw" / "ref_src" / "TWSE_t187ap03_L.json"
TPEX_INDUSTRY = DATA / "raw" / "ref_src" / "TPEx_mopsfin_t187ap03_O.json"

SPEC = dict(
    window=("2013-01-02", "2024-12-31"),
    half_split="2019-01-01",          # sub-periods for the sign check
    horizon=5,                        # label: values_long/label_h5
    min_n=15,                         # stocks needed on a date (the regression also needs 3 x number of variables)
    min_months=24,                    # fewer evaluable months -> "not evaluable", never counted as support
    controls=("own_r1", "own_r5", "own_r20", "sector_all_r1"),
    shuffles=100, seed=20261019,
    baseline_trials=45,               # after v1
    planned_extra_trials=2,           # T5 (supply_down pooled) and T6 (text_peer), registered separately in 預登記_圖特徵檢定_v2_供應.md
    alpha=0.05,
    # feature name -> edge selection, direction, drop same-group neighbours, keep only neighbours of another industry
    features=dict(
        tech=dict(edges=dict(relation="tech_peer"), direction="both", exclude_group=True, cross_sector=False),
        group=dict(edges=dict(relation="same_group"), direction="both", exclude_group=False, cross_sector=False),
        tech_x=dict(edges=dict(relation="tech_peer"), direction="both", exclude_group=True, cross_sector=True),
    ),
    # focus = the feature whose slope is tested; other = a second feature entered as a control (joint regression:
    # a stock needs both features, no imputation)
    tests=[
        dict(name="T1_tech_allsector", focus="tech", other=None),
        dict(name="T2_group_allsector", focus="group", other=None),
        dict(name="T3a_tech_given_group", focus="tech", other="group"),
        dict(name="T3b_group_given_tech", focus="group", other="tech"),
        dict(name="T4_tech_cross_sector", focus="tech_x", other=None),
    ],
)
FREEZE = pd.Timestamp("2024-12-31")


def inputs() -> dict:
    g = HERE / "graphfeat"
    return {"trial_long_v2.py": HERE / "trial_long_v2.py", "trial_long.py": HERE / "trial_long.py",
            "graphfeat/family.py": g / "family.py", "graphfeat/marginal.py": g / "marginal.py",
            "graphfeat/evaluate.py": g / "evaluate.py", "graphfeat/sector.py": g / "sector.py",
            "edges_all.csv": DATA / "integration" / "edges_all.csv",
            "residual_return.parquet": VALUES / "residual_return.parquet", "label_h5.parquet": VALUES / "label_h5.parquet",
            "TWSE_t187ap03_L.json": TWSE_INDUSTRY, "TPEx_mopsfin_t187ap03_O.json": TPEX_INDUSTRY,
            "node_sources.csv": DATA / "ref" / "node_sources.csv"}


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
    sector = load_industry(TWSE_INDUSTRY, TPEX_INDUSTRY)
    r1 = R.reindex(columns=t0)  # a few of the 150 listed after 2024-12-31 and stay all-NaN
    controls = {"own_r1": r1, "own_r5": r1.rolling(5, min_periods=4).sum(), "own_r20": r1.rolling(20, min_periods=15).sum(),
                "sector_all_r1": sector_peer_mean_all(R, sector).reindex(columns=t0)}
    E = load_edges_all(DATA / "integration" / "edges_all.csv")
    groups = dict(zip(src["node_id"], src["category"]))
    return R, label, t0, window, controls, E, groups, sector


def build_operators(E, sector, dates, t0, columns) -> dict:
    grp = select(E, relation="same_group")
    ops = {}
    for name, fs in SPEC["features"].items():
        sel = select(E, **fs["edges"])
        if fs["cross_sector"]:
            sel = cross_sector(sel, sector)
        ops[name] = (build_operator(sel, dates, t0, columns, direction=fs["direction"], weights="equal",
                                    exclude=grp if fs["exclude_group"] else None), len(sel))
    return ops


def main(synthetic: bool = False) -> None:
    t_start = time.time()
    R, label, t0, window, controls, E, groups, sector = prepare(synthetic)
    dates = R.index[window]
    Rw = R.loc[dates]
    X = Rw.to_numpy(float)
    ctl = [controls[c].loc[dates] for c in SPEC["controls"]]
    lab = label.reindex(index=dates, columns=t0)
    ops = build_operators(E, sector, dates, t0, list(Rw.columns))
    rng = np.random.default_rng(SPEC["seed"])
    results, slopes_csv = {}, {}
    for spec in SPEC["tests"]:
        op, n_edges = ops[spec["focus"]]
        other = [ops[spec["other"]][0].apply(X)] if spec["other"] else []
        controls_t = ctl + other
        res = fm_slopes(lab, op.apply(X), controls_t, SPEC["min_n"])
        out = summarize_slopes(res)
        ms = monthly(res["slope"])
        half = pd.Timestamp(SPEC["half_split"]).to_period("M")
        out.update(mt=mean_t(ms), h1=float(ms[ms.index < half].mean()), h2=float(ms[ms.index >= half].mean()),
                   edges=n_edges, evaluable=bool(len(ms) >= SPEC["min_months"]), mde=float(2.8 * mean_t(ms)["se"]),
                   focus=spec["focus"], other=spec["other"])
        tn = []
        for _ in range(SPEC["shuffles"]):
            perm = group_permutation(Rw.columns, groups, rng)
            rp = fm_slopes(lab, op.apply(X[:, perm]), controls_t, SPEC["min_n"])  # only the focus feature is placebo'd
            tn.append(summarize(rp["slope"])["t_month"])
        tn = np.asarray(tn, float)
        out["p_perm"] = float((1 + np.sum(np.abs(tn) >= abs(out["t"]))) / (1 + len(tn)))
        out["null_t_sd"] = float(np.nanstd(tn))
        results[spec["name"]] = out
        slopes_csv[spec["name"]] = res["slope"]
        print(f"{spec['name']:22s} t={out['t']:+.2f} slope={out['slope']:+.4f} months={out['months']} n={out['mean_n']:.1f} "
              f"perm_p={out['p_perm']:.3f}  [{time.time() - t_start:.0f}s]", flush=True)

    # Holm over the family of five (alpha = 0.05, two-sided)
    names = [s["name"] for s in SPEC["tests"]]
    order = sorted(names, key=lambda n: results[n]["p"] if results[n]["p"] == results[n]["p"] else 1.0)
    prev = 0.0
    for k, n in enumerate(order):
        p = results[n]["p"] if results[n]["p"] == results[n]["p"] else 1.0
        prev = max(prev, min(1.0, (len(order) - k) * p))
        results[n]["p_holm"] = prev
    n_total = SPEC["baseline_trials"] + len(SPEC["tests"]) + SPEC["planned_extra_trials"]
    for n in names:
        r = results[n]
        r["pass_holm"] = bool(r["evaluable"] and r["p_holm"] < SPEC["alpha"] and r["slope"] > 0)
        r["pass_perm"] = bool(r["p_perm"] < SPEC["alpha"])
        r["pass_halves"] = bool(r["h1"] > 0 and r["h2"] > 0)
        r["useful"] = r["pass_holm"] and r["pass_perm"] and r["pass_halves"]
        r["pass_team_wide"] = bool(r["evaluable"] and r["p"] < SPEC["alpha"] / n_total)
    summary = dict(synthetic=synthetic, n_trials_total=n_total, team_threshold=SPEC["alpha"] / n_total,
                   passed=[n for n in names if results[n]["useful"]],
                   hashes={k: sha(p) for k, p in inputs().items()}, seconds=round(time.time() - t_start))
    tag = "_synthetic" if synthetic else ""
    (HERE / f"多關係圖檢定結果_v2{tag}.json").write_text(json.dumps({"summary": summary, "tests": results}, indent=1, ensure_ascii=False,
                                                              default=float), encoding="utf-8")
    pd.DataFrame(slopes_csv).to_csv(HERE / f"多關係圖檢定_每日斜率_v2{tag}.csv", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "hashes"}, ensure_ascii=False))


if __name__ == "__main__":
    syn = "--synthetic" in sys.argv
    if "--shuffles" in sys.argv:
        assert syn, "--shuffles only shortens the synthetic machinery check; the real run uses SPEC"
        SPEC["shuffles"] = int(sys.argv[sys.argv.index("--shuffles") + 1])
    main(synthetic=syn)

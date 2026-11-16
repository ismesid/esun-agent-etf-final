"""Pre-registered v2 tests on the extended edge table (圖譜特徵/預登記_圖特徵檢定_v2_供應.md).

  T5  supply_down on every Taiwan stock that has a supplier-of edge to a customer with a value (not only the 150): each
      edge is used from both ends, so a named supplier of a T0 company becomes a tested stock. Pooled slope is the test;
      the T0-only slope on the same feature is a required consistency check.
  T6  text_peer, now evaluable because the annual reports of FY2012-FY2021 were added (v1: 20 months, not evaluable).

Same machinery as trial_long_v2.py (frozen by its registration): same controls (own 1/5/20-day, market-wide industry),
same slope statistic, same permutation placebo. Reads the rebuilt edge table in integration_v2/; nothing after 2024-12-31.

    py -3.14 trial_long_v2_supply.py
    py -3.14 trial_long_v2_supply.py --synthetic [--edges-dir integration] [--shuffles 6]   machinery check only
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
from graphfeat.sector import load_industry, sector_peer_mean_all
from trial_long import mean_t, monthly, sha
from trial_long_v2 import DATA, FREEZE, SPEC as SPEC_V2, TPEX_INDUSTRY, TWSE_INDUSTRY, VALUES

HERE = Path(__file__).parent
SPEC = dict(
    window=SPEC_V2["window"], half_split=SPEC_V2["half_split"], min_n=SPEC_V2["min_n"], min_months=SPEC_V2["min_months"],
    controls=SPEC_V2["controls"], shuffles=100, seed=20261020, alpha=0.05,
    n_trials_total=SPEC_V2["baseline_trials"] + len(SPEC_V2["tests"]) + SPEC_V2["planned_extra_trials"],
    edges_dir="integration_v2",
    # pool: "tw_all" = every 4-digit Taiwan stock with an industry code and a label; "t0" = the 150
    tests=[
        dict(name="T5_supply_down_pooled", edges=dict(relation="supplier_of"), direction="down", exclude_group=True, pool="tw_all"),
        dict(name="T6_text_peer", edges=dict(relation="text_peer"), direction="both", exclude_group=True, pool="t0"),
    ],
)


def inputs() -> dict:
    g = HERE / "graphfeat"
    e = DATA / SPEC["edges_dir"]
    return {"trial_long_v2_supply.py": HERE / "trial_long_v2_supply.py", "trial_long_v2.py": HERE / "trial_long_v2.py",
            "trial_long.py": HERE / "trial_long.py", "graphfeat/family.py": g / "family.py", "graphfeat/marginal.py": g / "marginal.py",
            "graphfeat/evaluate.py": g / "evaluate.py", "graphfeat/sector.py": g / "sector.py",
            "edges_all.csv (v2)": e / "edges_all.csv",
            "residual_return.parquet": VALUES / "residual_return.parquet", "label_h5.parquet": VALUES / "label_h5.parquet",
            "label_h5_all.parquet": VALUES / "label_h5_all.parquet",
            "TWSE_t187ap03_L.json": TWSE_INDUSTRY, "TPEx_mopsfin_t187ap03_O.json": TPEX_INDUSTRY,
            "node_sources.csv": DATA / "ref" / "node_sources.csv"}


def prepare(synthetic: bool):
    R = pd.read_parquet(VALUES / "residual_return.parquet")
    label = pd.read_parquet(VALUES / "label_h5_all.parquet")
    assert R.index.max() <= FREEZE and label.index.max() <= FREEZE, "panel reaches into the final-review window"
    src = pd.read_csv(DATA / "ref" / "node_sources.csv", dtype=str, keep_default_na=False)
    t0 = sorted(src.loc[src["category"] == "T0_150", "node_id"])
    sector = load_industry(TWSE_INDUSTRY, TPEX_INDUSTRY)
    tw_all = [c for c in R.columns if c in sector and c.isdigit() and len(c) == 4 and c in label.columns]
    if synthetic:
        rng = np.random.default_rng(SPEC["seed"])
        R = pd.DataFrame(rng.standard_normal(R.shape), index=R.index, columns=R.columns).where(R.notna())
        label = pd.DataFrame(rng.standard_normal(label.shape), index=label.index, columns=label.columns).where(label.notna())
    lo, hi = SPEC["window"]
    window = (R.index >= lo) & (R.index <= hi)
    dates = R.index[window]
    r1 = R.reindex(columns=tw_all)
    controls = {"own_r1": r1, "own_r5": r1.rolling(5, min_periods=4).sum(), "own_r20": r1.rolling(20, min_periods=15).sum(),
                "sector_all_r1": sector_peer_mean_all(R, sector).reindex(columns=tw_all)}
    E = load_edges_all(DATA / SPEC["edges_dir"] / "edges_all.csv")
    groups = dict(zip(src["node_id"], src["category"]))
    return R, label, t0, tw_all, dates, controls, E, groups


def main(synthetic: bool = False) -> None:
    t_start = time.time()
    R, label, t0, tw_all, dates, controls, E, groups = prepare(synthetic)
    Rw = R.loc[dates]
    X = Rw.to_numpy(float)
    grp = select(E, relation="same_group")
    rng = np.random.default_rng(SPEC["seed"])
    half = pd.Timestamp(SPEC["half_split"]).to_period("M")
    results, slopes_csv = {}, {}
    for spec in SPEC["tests"]:
        pool = tw_all if spec["pool"] == "tw_all" else [c for c in t0 if c in tw_all]
        ctl = [controls[c].loc[dates, pool] for c in SPEC["controls"]]
        lab = label.reindex(index=dates, columns=pool)
        sel = select(E, **spec["edges"])
        op = build_operator(sel, dates, pool, list(Rw.columns), direction=spec["direction"], weights="equal",
                            exclude=grp if spec["exclude_group"] else None)
        feat = op.apply(X)
        res = fm_slopes(lab, feat, ctl, SPEC["min_n"])
        out = summarize_slopes(res)
        ms = monthly(res["slope"])
        out.update(mt=mean_t(ms), h1=float(ms[ms.index < half].mean()), h2=float(ms[ms.index >= half].mean()),
                   edges=int(len(sel)), evaluable=bool(len(ms) >= SPEC["min_months"]), mde=float(2.8 * mean_t(ms)["se"]),
                   pool=spec["pool"], stocks_ever_used=int(feat.notna().any().sum()))
        if spec["pool"] == "tw_all":   # required consistency check: the same feature, T0 rows only
            t0p = [c for c in t0 if c in pool]
            r0 = fm_slopes(lab[t0p], feat[t0p], [c[t0p] for c in ctl], SPEC["min_n"])
            m0 = monthly(r0["slope"])
            out["t0_only"] = dict(**summarize_slopes(r0), mt=mean_t(m0), h1=float(m0[m0.index < half].mean()),
                                  h2=float(m0[m0.index >= half].mean()))
        tn = []
        for _ in range(SPEC["shuffles"]):
            perm = group_permutation(Rw.columns, groups, rng)
            rp = fm_slopes(lab, op.apply(X[:, perm]), ctl, SPEC["min_n"])
            tn.append(summarize(rp["slope"])["t_month"])
        tn = np.asarray(tn, float)
        out["p_perm"] = float((1 + np.sum(np.abs(tn) >= abs(out["t"]))) / (1 + len(tn)))
        out["null_t_sd"] = float(np.nanstd(tn))
        results[spec["name"]] = out
        slopes_csv[spec["name"]] = res["slope"]
        print(f"{spec['name']:24s} t={out['t']:+.2f} slope={out['slope']:+.4f} months={out['months']} n={out['mean_n']:.1f} "
              f"perm_p={out['p_perm']:.3f}  [{time.time() - t_start:.0f}s]", flush=True)

    names = [s["name"] for s in SPEC["tests"]]
    order = sorted(names, key=lambda n: results[n]["p"] if results[n]["p"] == results[n]["p"] else 1.0)
    prev = 0.0
    for k, n in enumerate(order):
        p = results[n]["p"] if results[n]["p"] == results[n]["p"] else 1.0
        prev = max(prev, min(1.0, (len(order) - k) * p))
        results[n]["p_holm"] = prev
    for n in names:
        r = results[n]
        r["pass_holm"] = bool(r["evaluable"] and r["p_holm"] < SPEC["alpha"] and r["slope"] > 0)
        r["pass_perm"] = bool(r["p_perm"] < SPEC["alpha"])
        r["pass_halves"] = bool(r["h1"] > 0 and r["h2"] > 0)
        r["pass_t0_sign"] = bool(r["t0_only"]["slope"] > 0) if "t0_only" in r else True
        r["useful"] = r["pass_holm"] and r["pass_perm"] and r["pass_halves"] and r["pass_t0_sign"]
        r["pass_team_wide"] = bool(r["evaluable"] and r["p"] < SPEC["alpha"] / SPEC["n_trials_total"])
    summary = dict(synthetic=synthetic, n_trials_total=SPEC["n_trials_total"], team_threshold=SPEC["alpha"] / SPEC["n_trials_total"],
                   passed=[n for n in names if results[n]["useful"]],
                   hashes={k: sha(p) for k, p in inputs().items()}, seconds=round(time.time() - t_start))
    tag = "_synthetic" if synthetic else ""
    (HERE / f"多關係圖檢定結果_v2_供應{tag}.json").write_text(json.dumps({"summary": summary, "tests": results}, indent=1, ensure_ascii=False,
                                                                  default=float), encoding="utf-8")
    pd.DataFrame(slopes_csv).to_csv(HERE / f"多關係圖檢定_每日斜率_v2_供應{tag}.csv", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "hashes"}, ensure_ascii=False))


if __name__ == "__main__":
    syn = "--synthetic" in sys.argv
    if "--edges-dir" in sys.argv:
        assert syn, "--edges-dir only redirects the synthetic machinery check; the real run uses SPEC"
        SPEC["edges_dir"] = sys.argv[sys.argv.index("--edges-dir") + 1]
    if "--shuffles" in sys.argv:
        assert syn, "--shuffles only shortens the synthetic machinery check; the real run uses SPEC"
        SPEC["shuffles"] = int(sys.argv[sys.argv.index("--shuffles") + 1])
    main(synthetic=syn)

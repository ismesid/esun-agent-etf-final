"""Pre-registered v4 test on the edge table extended to FY2012-FY2025 annual reports (圖譜特徵/預登記_圖特徵檢定_v4.md).

  V4a  supply_down with the customers' 5-day residual sum (the one v3 test that passed), on the extended edges
  V4b  text_peer with the neighbours' last-session residual, now with history from 2013 (v2 T6 had 67 months from 2019-06)

Same machinery as trial_long_v2.py / trial_long_v3.py (both frozen): same controls (plus the 5-day industry control for
the 5-day feature), same slope statistic and permutation placebo. Tradables = the 150; edges = integration_v3.

    py -3.14 trial_long_v4.py
    py -3.14 trial_long_v4.py --check      coverage counts + known-answer checks (synthetic), before registration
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
from graphfeat.sector import sector_peer_mean_all
from trial_long import mean_t, monthly, sha
import trial_long_v2 as V2

HERE = Path(__file__).parent
SPEC = dict(
    window=V2.SPEC["window"], half_split=V2.SPEC["half_split"], min_n=V2.SPEC["min_n"], min_months=V2.SPEC["min_months"],
    base_controls=V2.SPEC["controls"], shuffles=100, seed=20261022, alpha=0.05,
    baseline_trials=58,               # after v3
    edges_dir="integration_v3",
    tests=[
        dict(name="V4a_supply_down_r5", edges=dict(relation="supplier_of"), direction="down", exclude_group=True, w=5),
        dict(name="V4b_text_peer_r1", edges=dict(relation="text_peer"), direction="both", exclude_group=True, w=1),
    ],
)


def inputs() -> dict:
    d = V2.inputs()
    d.pop("edges_all.csv")
    d.update({"trial_long_v4.py": HERE / "trial_long_v4.py", "edges_all.csv (v3)": V2.DATA / SPEC["edges_dir"] / "edges_all.csv"})
    return d


def prepare(synthetic: bool):
    R, label, t0, window, controls, _, groups, sector = V2.prepare(synthetic)
    E = load_edges_all(V2.DATA / SPEC["edges_dir"] / "edges_all.csv")
    values = {1: R, 5: R.rolling(5, min_periods=4).sum()}
    controls["sector_all_r5"] = sector_peer_mean_all(values[5], sector).reindex(columns=t0)
    return R, values, label, t0, window, controls, E, groups


def setup(spec, E, dates, t0, columns, controls, values):
    grp = select(E, relation="same_group")
    sel = select(E, **spec["edges"])
    op = build_operator(sel, dates, t0, columns, direction=spec["direction"], weights="equal",
                        exclude=grp if spec["exclude_group"] else None)
    names = SPEC["base_controls"] + (("sector_all_r5",) if spec["w"] == 5 else ())
    return op, len(sel), [controls[c].loc[dates] for c in names], values[spec["w"]].loc[dates].to_numpy(float)


def zrow(f: pd.DataFrame) -> pd.DataFrame:
    return f.sub(f.mean(axis=1), axis=0).div(f.std(axis=1), axis=0)


def check() -> None:
    for synthetic in (False, True):
        R, values, label, t0, window, controls, E, groups = prepare(synthetic)
        dates = R.index[window]
        cols = list(R.columns)
        lab = label.reindex(index=dates, columns=t0)
        rng = np.random.default_rng(19)
        print("coverage:" if not synthetic else f"\n{'test':20s} {'null t':>8s} {'planted t':>10s} {'placebo t':>10s}")
        for spec in SPEC["tests"]:
            op, n_edges, ctl, X = setup(spec, E, dates, t0, cols, controls, values)
            feat = op.apply(X)
            if not synthetic:
                have = feat.notna() & lab.notna()
                for c in ctl:
                    have &= c.notna()
                n = have.sum(axis=1)
                ok = n >= SPEC["min_n"]
                print(f"  {spec['name']:20s} edges {n_edges:,}, mean {n[ok].mean():.1f}/day, months ok "
                      f"{int(ok.groupby(n.index.to_period('M')).any().sum())}, first {n[ok].index[0].date()}")
                continue
            null = summarize_slopes(fm_slopes(lab, feat, ctl, SPEC["min_n"]))
            pl_lab = lab + 0.05 * zrow(feat).reindex_like(lab).fillna(0.0)
            pl = summarize_slopes(fm_slopes(pl_lab, feat, ctl, SPEC["min_n"]))
            plc = summarize_slopes(fm_slopes(pl_lab, op.apply(X[:, group_permutation(cols, groups, rng)]), ctl, SPEC["min_n"]))
            print(f"{spec['name']:20s} {null['t']:+8.2f} {pl['t']:+10.2f} {plc['t']:+10.2f}")


def main() -> None:
    t_start = time.time()
    R, values, label, t0, window, controls, E, groups = prepare(False)
    dates = R.index[window]
    cols = list(R.columns)
    lab = label.reindex(index=dates, columns=t0)
    rng = np.random.default_rng(SPEC["seed"])
    half = pd.Timestamp(SPEC["half_split"]).to_period("M")
    results, slopes_csv = {}, {}
    for spec in SPEC["tests"]:
        op, n_edges, ctl, X = setup(spec, E, dates, t0, cols, controls, values)
        res = fm_slopes(lab, op.apply(X), ctl, SPEC["min_n"])
        out = summarize_slopes(res)
        ms = monthly(res["slope"])
        out.update(mt=mean_t(ms), h1=float(ms[ms.index < half].mean()), h2=float(ms[ms.index >= half].mean()),
                   edges=n_edges, evaluable=bool(len(ms) >= SPEC["min_months"]), mde=float(2.8 * mean_t(ms)["se"]))
        tn = []
        for _ in range(SPEC["shuffles"]):
            rp = fm_slopes(lab, op.apply(X[:, group_permutation(cols, groups, rng)]), ctl, SPEC["min_n"])
            tn.append(summarize(rp["slope"])["t_month"])
        tn = np.asarray(tn, float)
        out["p_perm"] = float((1 + np.sum(np.abs(tn) >= abs(out["t"]))) / (1 + len(tn)))
        results[spec["name"]] = out
        slopes_csv[spec["name"]] = res["slope"]
        print(f"{spec['name']:20s} t={out['t']:+.2f} slope={out['slope']:+.4f} months={out['months']} n={out['mean_n']:.1f} "
              f"perm_p={out['p_perm']:.3f}  [{time.time() - t_start:.0f}s]", flush=True)
    names = [s["name"] for s in SPEC["tests"]]
    order = sorted(names, key=lambda n: results[n]["p"] if results[n]["p"] == results[n]["p"] else 1.0)
    prev = 0.0
    for k, n in enumerate(order):
        p = results[n]["p"] if results[n]["p"] == results[n]["p"] else 1.0
        prev = max(prev, min(1.0, (len(order) - k) * p))
        results[n]["p_holm"] = prev
    n_total = SPEC["baseline_trials"] + len(names)
    for n in names:
        r = results[n]
        r["pass_holm"] = bool(r["evaluable"] and r["p_holm"] < SPEC["alpha"] and r["slope"] > 0)
        r["pass_perm"] = bool(r["p_perm"] < SPEC["alpha"])
        r["pass_halves"] = bool(r["h1"] > 0 and r["h2"] > 0)
        r["useful"] = r["pass_holm"] and r["pass_perm"] and r["pass_halves"]
        r["pass_team_wide"] = bool(r["evaluable"] and r["p"] < SPEC["alpha"] / n_total)
    summary = dict(n_trials_total=n_total, team_threshold=SPEC["alpha"] / n_total, passed=[n for n in names if results[n]["useful"]],
                   hashes={k: sha(p) for k, p in inputs().items()}, seconds=round(time.time() - t_start))
    (HERE / "多關係圖檢定結果_v4.json").write_text(json.dumps({"summary": summary, "tests": results}, indent=1, ensure_ascii=False,
                                                         default=float), encoding="utf-8")
    pd.DataFrame(slopes_csv).to_csv(HERE / "多關係圖檢定_每日斜率_v4.csv", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "hashes"}, ensure_ascii=False))


if __name__ == "__main__":
    check() if "--check" in sys.argv else main()

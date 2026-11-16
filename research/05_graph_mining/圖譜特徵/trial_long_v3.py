"""Pre-registered v3 test: neighbour returns over longer windows (圖譜特徵/預登記_圖特徵檢定_v3.md).

v1/v2 used the neighbours' last-session residual only, while the literature on customer, industry and technology
momentum uses the neighbours' return over the past month (slow diffusion). Here the neighbour value is the sum of each
neighbour's residuals over the last 5 or 20 decision dates. Same machinery as trial_long_v2.py (frozen); the controls add
the window-matched industry control `sector_all_r{w}` so a longer-window neighbour feature is not industry momentum in
disguise. Tradables = the 150; edges = integration_v2. Nothing after 2024-12-31.

    py -3.14 trial_long_v3.py              -> 多關係圖檢定結果_v3.json, 多關係圖檢定_每日斜率_v3.csv
    py -3.14 trial_long_v3.py --synthetic [--shuffles 6]    machinery check only
    py -3.14 trial_long_v3.py --check      coverage counts + known-answer checks (synthetic), before registration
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
    base_controls=V2.SPEC["controls"],      # own_r1, own_r5, own_r20, sector_all_r1
    min_periods={5: 4, 20: 15},             # same rule as own_r5 / own_r20
    shuffles=100, seed=20261021, alpha=0.05,
    baseline_trials=52,                     # after v2 (T1-T6)
    edges_dir="integration_v2",
    features=dict(
        supply_down=dict(edges=dict(relation="supplier_of"), direction="down", exclude_group=True),
        tech_peer=dict(edges=dict(relation="tech_peer"), direction="both", exclude_group=True),
        group_peer=dict(edges=dict(relation="same_group"), direction="both", exclude_group=False),
    ),
    tests=[dict(name=f"{f}_r{w}", feature=f, w=w) for f in ("supply_down", "tech_peer", "group_peer") for w in (5, 20)],
)


def inputs() -> dict:
    d = V2.inputs()
    d.pop("edges_all.csv")
    d.update({"trial_long_v3.py": HERE / "trial_long_v3.py", "edges_all.csv (v2)": V2.DATA / SPEC["edges_dir"] / "edges_all.csv"})
    return d


def roll(R: pd.DataFrame, w: int) -> pd.DataFrame:
    return R.rolling(w, min_periods=SPEC["min_periods"][w]).sum()


def prepare(synthetic: bool):
    R, label, t0, window, controls, _, groups, sector = V2.prepare(synthetic)
    E = load_edges_all(V2.DATA / SPEC["edges_dir"] / "edges_all.csv")
    rolled = {w: roll(R, w) for w in (5, 20)}
    for w in (5, 20):  # window-matched industry control: mean of the other stocks' w-day sums in the same industry
        controls[f"sector_all_r{w}"] = sector_peer_mean_all(rolled[w], sector).reindex(columns=t0)
    return R, rolled, label, t0, window, controls, E, groups


def operators(E, dates, t0, columns) -> dict:
    grp = select(E, relation="same_group")
    out = {}
    for name, fs in SPEC["features"].items():
        sel = select(E, **fs["edges"])
        out[name] = (build_operator(sel, dates, t0, columns, direction=fs["direction"], weights="equal",
                                    exclude=grp if fs["exclude_group"] else None), len(sel))
    return out


def zrow(f: pd.DataFrame) -> pd.DataFrame:
    return f.sub(f.mean(axis=1), axis=0).div(f.std(axis=1), axis=0)


def check() -> None:
    """Coverage on the real panel (cells only) and known-answer checks on synthetic returns."""
    for synthetic in (False, True):
        R, rolled, label, t0, window, controls, E, groups = prepare(synthetic)
        dates = R.index[window]
        cols = list(R.columns)
        ops = operators(E, dates, t0, cols)
        lab = label.reindex(index=dates, columns=t0)
        rng = np.random.default_rng(17)
        if not synthetic:
            print("coverage (stocks/day with feature, controls and label):")
        else:
            print(f"\n{'test':16s} {'null t':>8s} {'planted t':>10s} {'placebo t':>10s}")
        for spec in SPEC["tests"]:
            w = spec["w"]
            ctl = [controls[c].loc[dates] for c in SPEC["base_controls"] + (f"sector_all_r{w}",)]
            Xw = rolled[w].loc[dates].to_numpy(float)
            op = ops[spec["feature"]][0]
            feat = op.apply(Xw)
            if not synthetic:
                have = feat.notna() & lab.notna()
                for c in ctl:
                    have &= c.notna()
                n = have.sum(axis=1)
                print(f"  {spec['name']:16s} mean {n[n >= SPEC['min_n']].mean():.1f}, months ok "
                      f"{int((n >= SPEC['min_n']).groupby(n.index.to_period('M')).any().sum())}")
                continue
            null = summarize_slopes(fm_slopes(lab, feat, ctl, SPEC["min_n"]))
            pl_lab = lab + 0.05 * zrow(feat).reindex_like(lab).fillna(0.0)
            pl = summarize_slopes(fm_slopes(pl_lab, feat, ctl, SPEC["min_n"]))
            plc = summarize_slopes(fm_slopes(pl_lab, op.apply(Xw[:, group_permutation(cols, groups, rng)]), ctl, SPEC["min_n"]))
            print(f"{spec['name']:16s} {null['t']:+8.2f} {pl['t']:+10.2f} {plc['t']:+10.2f}")


def main(synthetic: bool = False) -> None:
    t_start = time.time()
    R, rolled, label, t0, window, controls, E, groups = prepare(synthetic)
    dates = R.index[window]
    cols = list(R.columns)
    ops = operators(E, dates, t0, cols)
    lab = label.reindex(index=dates, columns=t0)
    rng = np.random.default_rng(SPEC["seed"])
    half = pd.Timestamp(SPEC["half_split"]).to_period("M")
    results, slopes_csv = {}, {}
    for spec in SPEC["tests"]:
        w = spec["w"]
        ctl = [controls[c].loc[dates] for c in SPEC["base_controls"] + (f"sector_all_r{w}",)]
        Xw = rolled[w].loc[dates].to_numpy(float)
        op, n_edges = ops[spec["feature"]]
        res = fm_slopes(lab, op.apply(Xw), ctl, SPEC["min_n"])
        out = summarize_slopes(res)
        ms = monthly(res["slope"])
        out.update(mt=mean_t(ms), h1=float(ms[ms.index < half].mean()), h2=float(ms[ms.index >= half].mean()),
                   edges=n_edges, evaluable=bool(len(ms) >= SPEC["min_months"]), mde=float(2.8 * mean_t(ms)["se"]))
        tn = []
        for _ in range(SPEC["shuffles"]):
            rp = fm_slopes(lab, op.apply(Xw[:, group_permutation(cols, groups, rng)]), ctl, SPEC["min_n"])
            tn.append(summarize(rp["slope"])["t_month"])
        tn = np.asarray(tn, float)
        out["p_perm"] = float((1 + np.sum(np.abs(tn) >= abs(out["t"]))) / (1 + len(tn)))
        results[spec["name"]] = out
        slopes_csv[spec["name"]] = res["slope"]
        print(f"{spec['name']:16s} t={out['t']:+.2f} slope={out['slope']:+.4f} months={out['months']} n={out['mean_n']:.1f} "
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
    summary = dict(synthetic=synthetic, n_trials_total=n_total, team_threshold=SPEC["alpha"] / n_total,
                   passed=[n for n in names if results[n]["useful"]],
                   hashes={k: sha(p) for k, p in inputs().items()}, seconds=round(time.time() - t_start))
    tag = "_synthetic" if synthetic else ""
    (HERE / f"多關係圖檢定結果_v3{tag}.json").write_text(json.dumps({"summary": summary, "tests": results}, indent=1,
                                                              ensure_ascii=False, default=float), encoding="utf-8")
    pd.DataFrame(slopes_csv).to_csv(HERE / f"多關係圖檢定_每日斜率_v3{tag}.csv", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "hashes"}, ensure_ascii=False))


if __name__ == "__main__":
    if "--check" in sys.argv:
        check()
        sys.exit()
    syn = "--synthetic" in sys.argv
    if "--shuffles" in sys.argv:
        assert syn, "--shuffles only shortens the synthetic machinery check; the real run uses SPEC"
        SPEC["shuffles"] = int(sys.argv[sys.argv.index("--shuffles") + 1])
    main(synthetic=syn)

"""Second walk-forward (預登記_圖因子walkforward_v2.md): can trading less often, or a slower graph signal, turn the graph
factors into a gain over F4? Same engine, pool, folds, seasons, weights rule and placebo as wf_graph.py (v1).

    py -3.14 -X utf8 wf_graph_v2.py --rv D:\\esun-agent-fund\\examination\\remediation_v1 [--placebo 40]

Rebalancing every 5 trading days needs no engine change: on the other days the scores are left empty, which sends
remediation_v1's decide() into its documented fallback for held positions (no rebalancing, only trims of positions
above the trigger caps). Rebalance days are each season's first day and every 5th trading day after it.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from wf_graph import (BOOT, F4, GRAPH, HERE, MAIN, SEED_PLACEBO, TOL_SEASON, block_boot, holm, ic5, load_rv, pair, score,
                      seasons, sha, shuffle_within_dates, train_mask, verdict, wide)

PREREG = HERE / "預登記_圖因子walkforward_v2.md"
GRAPH_R10 = HERE / "outputs" / "graph_factors_wf_v2_r10.parquet"
OUT = HERE / "outputs" / "wf_v2"
G_FAST = ["tech_peer", "group_peer", "supply_down_r5"]          # v1's three
G_R10 = ["tech_peer_r10", "group_peer_r10", "supply_down_r10"]
SETS = {"F4": F4, "F4G": F4 + G_FAST, "F4G10": F4 + G_R10}
EVERY = 5
TESTS = [("H1", "F4G_w5", "F4_w5", "F4G", True), ("H2", "F4G10", "F4", "F4G10", False), ("H3", "F4G10_w5", "F4_w5", "F4G10", True)]


def rebalance_rows(dates: pd.DatetimeIndex, win: list, every: int = EVERY) -> np.ndarray:
    """True on each season's first day and every `every`-th trading day after it, within the season."""
    out = np.zeros(len(dates), bool)
    for a, b in win:
        i, j = dates.get_loc(a), dates.get_loc(b)
        out[i:j + 1:every] = True
    return out


def thin(S: pd.DataFrame, rows: np.ndarray) -> pd.DataFrame:
    """Scores only on rebalance rows; empty elsewhere (the engine then holds)."""
    return S.where(pd.Series(rows, index=S.index), axis=0)


def fold_scores_any(fac, label, eligible, folds, f4_ic, sets, graph_names):
    """wf_graph.fold_scores for any graph factor names: F4 weights from their table, graph weights = |IC5| on the
    same training rows."""
    dates = eligible.index
    out = {k: pd.DataFrame(np.nan, index=dates, columns=eligible.columns) for k in sets}
    wrows = []
    for f in folds.itertuples():
        rows = train_mask(dates, f.cutoff)
        test = (dates >= pd.Timestamp(f.test_start)) & (dates <= pd.Timestamp(f.test_end))
        w = {n: abs(float(f4_ic.loc[(str(f.fold), n)])) for n in F4}
        for n in graph_names:
            w[n] = abs(ic5(fac[n], label, eligible, rows))
        for k, names in sets.items():
            out[k].loc[test] = score({n: fac[n] for n in names}, eligible, {n: w[n] for n in names}).loc[test]
        wrows += [dict(fold=f.fold, factor=n, weight=w[n]) for n in w]
    return out, pd.DataFrame(wrows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rv", required=True)
    ap.add_argument("--placebo", type=int, default=40)
    x = ap.parse_args()
    rv = Path(os.path.abspath(x.rv))
    OUT.mkdir(parents=True, exist_ok=True)
    reg = OUT / "PREREG_SHA256.txt"
    assert reg.exists(), "registration not frozen"
    assert sha(PREREG) == reg.read_text().split()[0], "registration changed after it was frozen"
    log = open(OUT / "run.log", "w", encoding="utf-8")

    def say(*a):
        s = " ".join(str(v) for v in a)
        print(s, flush=True)
        log.write(s + "\n")
        log.flush()

    rvmod = load_rv(rv)
    md, _ = rvmod("engine.data").load_market("pit", "cash")
    EngineConfig, simulate = rvmod("engine.decide").EngineConfig, rvmod("engine.run").simulate
    t0 = time.time()
    dates, codes = md.dates, list(md.codes)
    elig = pd.DataFrame(md.eligible, index=dates, columns=codes)
    import glob
    X = pd.concat(pd.read_parquet(f, columns=["date", "code"] + F4) for f in sorted(glob.glob(str(rv / "outputs/p3/handoff/predictors_*.parquet"))))
    L = pd.read_parquet(rv / "outputs/p3/handoff/labels.parquet")
    label = wide(L[L["horizon"] == 5], "label", dates, codes)
    fac = {n: wide(X, n, dates, codes) for n in F4}
    for path, names in ((GRAPH, G_FAST), (GRAPH_R10, G_R10)):
        G = pd.read_parquet(path)
        for n in names:
            fac[n] = wide(G, n, dates, codes, date_col="asof_date")
    folds = pd.read_csv(rv / "outputs/p3/fold_manifest.csv", encoding="utf-8-sig", dtype={"fold": str})
    folds = folds[folds["role"] == "formal"]
    f4_ic = pd.read_csv(rv / "outputs/p3/fold_factor_table.csv", encoding="utf-8-sig", dtype={"fold": str}).set_index(["fold", "factor"])["IC5_train"]
    win = seasons(dates, *MAIN)
    reb = rebalance_rows(dates, win)

    def run(S, kw=None):
        c = EngineConfig(**{**dict(lam=1.0, n=22, robust_sell_failures=1), **(kw or {}), "buy_cost": 0.001425, "sell_cost": 0.004425})
        rows = []
        for a, b in win:
            o, _, st = simulate(md, S.to_numpy() if isinstance(S, pd.DataFrame) else S, a, b, c, dividend_mode="official", stop_on_dq=True)
            rows.append(dict(decision=a.date(), ret=o.nav_plus_pot.iloc[-1] / 1e9 - 1, warns=int(o.warns.max()),
                             dq=bool(st.disqualified), turnover=o.turnover.sum(), cost=o.cost.sum()))
        return pd.DataFrame(rows)

    SC, wtab = fold_scores_any(fac, label, elig, folds, f4_ic, SETS, G_FAST + G_R10)
    wtab.to_csv(OUT / "weights_by_fold.csv", index=False, encoding="utf-8-sig")
    res = {"E0": run(np.where(md.eligible, 0.0, np.nan), dict(lam=0.0)), "F4": run(SC["F4"])}
    ref = pd.read_csv(rv / "outputs/p5/seasons.csv", encoding="utf-8-sig")
    ref = ref[(ref["window"] == "main_2020_2024") & (ref["strategy"] == "F4")]
    w1 = float((res["F4"]["ret"].to_numpy() - ref["ret"].to_numpy()).__abs__().max())
    say("W1 F4 vs p5 max |diff|", w1)
    assert len(ref) == len(res["F4"]) and w1 < TOL_SEASON, "W1 failed: stop"
    res |= {"F4_w5": run(thin(SC["F4"], reb)), "F4G_w5": run(thin(SC["F4G"], reb)),
            "F4G10": run(SC["F4G10"]), "F4G10_w5": run(thin(SC["F4G10"], reb))}
    say("strategies done", f"{time.time() - t0:.0f}s")

    test_rows = np.zeros(len(dates), bool)
    for f in folds.itertuples():
        test_rows |= np.asarray((dates >= pd.Timestamp(f.test_start)) & (dates <= pd.Timestamp(f.test_end)))
    wf = wtab.pivot(index="fold", columns="factor", values="weight")
    placebo = {}
    for h, strat, base, setname, weekly in TESTS:
        rng = np.random.default_rng(SEED_PLACEBO)
        names = [n for n in SETS[setname] if n not in F4]
        placebo[h] = []
        for k in range(x.placebo):
            pf = dict(fac) | {n: shuffle_within_dates(fac[n], elig, test_rows, rng) for n in names}
            S = pd.DataFrame(np.nan, index=dates, columns=codes)
            for f in folds.itertuples():
                test = (dates >= pd.Timestamp(f.test_start)) & (dates <= pd.Timestamp(f.test_end))
                S.loc[test] = score({n: pf[n] for n in SETS[setname]}, elig, wf.loc[f.fold, SETS[setname]].to_dict()).loc[test]
            r = run(thin(S, reb) if weekly else S)
            placebo[h].append(float((r["ret"] - res[base]["ret"]).mean()))
        say(h, "placebo done", f"{time.time() - t0:.0f}s")

    seasons_df = pd.concat([v.assign(strategy=k) for k, v in res.items()], ignore_index=True)
    seasons_df.to_csv(OUT / "seasons.csv", index=False, encoding="utf-8-sig")
    piv = seasons_df.pivot(index="decision", columns="strategy", values="ret")
    prim = [pair(piv, strat, base) | {"test": h} for h, strat, base, _, _ in TESTS]
    for p, ph in zip(prim, holm([p["p_one_sided"] for p in prim])):
        p["p_holm"] = ph
    extra = [pair(piv, "F4_w5", "F4") | {"test": "F4 weekly (descriptive trial)"}] + \
            [pair(piv, k, "F4") | {"test": "vs daily F4"} for k in ("F4G_w5", "F4G10_w5")] + \
            [pair(piv, k, "E0") | {"test": "vs E0"} for k in ("F4", "F4_w5", "F4G_w5", "F4G10", "F4G10_w5")]
    pd.DataFrame(prim + extra).to_csv(OUT / "pairs.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame({h: v for h, v in placebo.items()}).to_csv(OUT / "placebo.csv", index_label="draw")
    verdicts = {}
    for p, (h, strat, base, _, _) in zip(prim, TESTS):
        g = res[strat]
        verdicts[h] = verdict(p | {"p_one_sided": p["p_holm"]}, placebo[h], int(g["warns"].max()), int(g["dq"].sum())) | {"pair": p["pair"]}
    cost = seasons_df.groupby("strategy").agg(ret=("ret", "mean"), turnover=("turnover", "mean"), cost=("cost", "mean"),
                                              warns=("warns", "max"), dq=("dq", "sum"))
    cost.to_csv(OUT / "turnover_cost.csv", encoding="utf-8-sig")
    summary = dict(verdicts=verdicts, primary=prim, turnover_cost=cost.round(6).to_dict("index"),
                   inputs={"graph_factors_wf_v1.parquet": sha(GRAPH), "graph_factors_wf_v2_r10.parquet": sha(GRAPH_R10),
                           "wf_graph_v2.py": sha(Path(__file__)), "registration": sha(PREREG)}, seconds=round(time.time() - t0))
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    say(json.dumps(summary, ensure_ascii=False, indent=1, default=float))


if __name__ == "__main__":
    main()

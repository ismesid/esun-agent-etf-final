"""Walk-forward of F4 plus the three graph factors, in remediation_v1's own engine (預登記_圖因子walkforward_v1.md).

    py -3.14 -X utf8 wf_graph.py --rv <remediation_v1 folder whose inputs are present> [--placebo 40]
    py -3.14 -X utf8 wf_graph.py --rv <...> --check-only        replication checks W1, W2 only (no graph result)

Needs what remediation_v1's p3/p5 need (load_market("pit", "cash"): panel.pkl, pit_universe.csv,
official_universe_2026.csv, p2_market_extra.pkl; outputs/p3/handoff/predictors_*.parquet and labels.parquet) plus
outputs/graph_factors_wf_v1.parquet from export_wf_factors.py. Read-only on remediation_v1: imports its engine, writes
only to 圖譜特徵/outputs/wf_v1/.

Procedure (fixed by the registration; the code below is the registration's executable form):
  folds      the five formal folds of outputs/p3/fold_manifest.csv (test years 2020..2024, cutoff = previous 12-31);
             the 2025-26 viewed fold is NOT run (it is the graph factors' final-review window)
  F4 weights |IC5_train| from outputs/p3/fold_factor_table.csv (theirs, unchanged)
  graph wts  |IC5_train| computed here on the same training rows: d >= 2018-08-01 and d <= cutoff index - 21
  score      remediation_v1's score_from_factors generalised to any factor set: per factor, percentile rank among
             eligible stocks with a value -> z = (r - 0.5) / 0.2887, all signs +1; weighted mean over the factors a
             stock has, NaN unless they carry >= half the total weight
  engine     EngineConfig(lam=1.0, n=22, robust_sell_failures=1), official dividends, stop on disqualification;
             25-trading-day seasons from 2019-12-31 to 2024-12-31 (p5's MAIN window, 48 seasons)
  W1, W2     replication gates: our F4 and E0 season returns must equal p5/seasons.csv (|diff| < 1e-9) and our IC5 of
             DY, F_HOLD, CNTD60 must equal fold_factor_table (|diff| < 1e-9; REV_YOY_Z reported only, see the
             registration section 9); otherwise stop, nothing else is run
  placebo    the graph values of every test date shuffled among the eligible stocks that have one (same coverage, same
             weights), F4G re-run; K draws, seed 20261019
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
PREREG = HERE / "預登記_圖因子walkforward_v1.md"
GRAPH = HERE / "outputs" / "graph_factors_wf_v1.parquet"
OUT = HERE / "outputs" / "wf_v1"
F4 = ["DY", "F_HOLD", "REV_YOY_Z", "CNTD60"]
G3 = ["tech_peer", "group_peer", "supply_down_r5"]
SETS = {"F4G": F4 + G3, "F4_tech": F4 + ["tech_peer"], "F4_group": F4 + ["group_peer"], "F4_supply": F4 + ["supply_down_r5"]}
START = pd.Timestamp("2018-08-01")
HMAX = 20
MAIN = ("2019-12-31", "2024-12-31")
SEED_PLACEBO = 20261019
BOOT = dict(B=10000, L=4, seed=20261018)  # p5's block bootstrap
TOL_SEASON, TOL_IC = 1e-9, 1e-9
# W2 checks our IC code on the F4 factors whose handoff values are the ones their walk-forward used. REV_YOY_Z is
# reported, not gated: its handoff values differ from theirs on the first training rows only (registration section 9).
W2_GATED = ["DY", "F_HOLD", "CNTD60"]


def load_rv(rv: Path, name: str = "rv1src"):
    """Import remediation_v1's `src` package under its own name. joyce's mvp, which nodedata uses, is also a package
    called `src`, so a plain `import src.engine` picks whichever came first. Its modules import each other relatively."""
    import importlib
    import importlib.util
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, Path(rv) / "src" / "__init__.py",
                                                      submodule_search_locations=[str(Path(rv) / "src")])
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return lambda sub: importlib.import_module(f"{name}.{sub}")


# ------------------------------------------------------------------ pure pieces (tested on synthetic data)
def score(fac: dict, eligible: pd.DataFrame, weights: dict) -> pd.DataFrame:
    """remediation_v1 src/live/factors.score_from_factors for an arbitrary factor set (all signs +1)."""
    names = list(weights)
    ws = np.array([weights[n] for n in names], float)
    ws = ws / ws.sum()
    acc = cnt = None
    for n, wi in zip(names, ws):
        r = fac[n].astype("float32").astype(float).where(eligible).rank(axis=1, pct=True)
        z = (r - 0.5) / 0.2887
        a, c = z.fillna(0) * wi, z.notna() * wi
        acc = a if acc is None else acc + a
        cnt = c if cnt is None else cnt + c
    s = (acc / cnt.where(cnt > 0)).where(cnt >= 0.5)
    return s.where(eligible)


def train_mask(dates: pd.DatetimeIndex, cutoff) -> np.ndarray:
    """p3_walkforward.train_mask: rows from 2018-08-01 whose 20-day label has matured by the cutoff."""
    ci = int(np.searchsorted(dates.values, np.datetime64(pd.Timestamp(cutoff)), side="right")) - 1
    return np.asarray((dates >= START) & (np.arange(len(dates)) <= ci - (HMAX + 1)))


def ic5(fac: pd.DataFrame, label: pd.DataFrame, eligible: pd.DataFrame, rows: np.ndarray) -> float:
    """Mean over the training rows of the daily Spearman correlation between factor and 5-day label (eligible, both present)."""
    f = fac.where(eligible & label.notna()).loc[rows]
    y = label.where(eligible & fac.notna()).loc[rows]
    rf, ry = f.rank(axis=1), y.rank(axis=1)
    rf, ry = rf.sub(rf.mean(axis=1), axis=0), ry.sub(ry.mean(axis=1), axis=0)
    num = (rf * ry).sum(axis=1)
    den = np.sqrt((rf ** 2).sum(axis=1) * (ry ** 2).sum(axis=1))
    ok = rf.notna().sum(axis=1) >= 3
    return float((num / den.where(den > 0))[ok].mean())


def fold_scores(fac: dict, label: pd.DataFrame, eligible: pd.DataFrame, folds: pd.DataFrame, f4_ic: pd.DataFrame,
                sets: dict) -> tuple[dict, pd.DataFrame]:
    """Score arrays per factor set, test rows of each fold filled, others NaN; plus the weight table used."""
    dates = eligible.index
    out = {k: pd.DataFrame(np.nan, index=dates, columns=eligible.columns) for k in sets}
    wrows = []
    for f in folds.itertuples():
        rows = train_mask(dates, f.cutoff)
        test = (dates >= pd.Timestamp(f.test_start)) & (dates <= pd.Timestamp(f.test_end))
        assert not (rows & test).any()
        w = {n: abs(float(f4_ic.loc[(str(f.fold), n)])) for n in F4}
        for n in G3:
            w[n] = abs(ic5(fac[n], label, eligible, rows))
        for k, names in sets.items():
            s = score({n: fac[n] for n in names}, eligible, {n: w[n] for n in names})
            out[k].loc[test] = s.loc[test]
        wrows += [dict(fold=f.fold, factor=n, weight=w[n], source="fold_factor_table" if n in F4 else "ic5_here") for n in w]
    return out, pd.DataFrame(wrows)


def shuffle_within_dates(x: pd.DataFrame, eligible: pd.DataFrame, rows: np.ndarray, rng: np.random.Generator) -> pd.DataFrame:
    """Placebo: on each selected date, the values present among eligible stocks are reassigned at random among the same cells."""
    a = x.to_numpy(float).copy()
    m = (eligible.to_numpy(bool) & ~np.isnan(a))
    for k in np.where(rows)[0]:
        idx = np.where(m[k])[0]
        if len(idx) > 1:
            a[k, idx] = a[k, idx[rng.permutation(len(idx))]]
    return pd.DataFrame(a, index=x.index, columns=x.columns)


def seasons(dates: pd.DatetimeIndex, first_decision, last_end) -> list:
    """p5_run_experiments.seasons: consecutive 25-trading-day seasons."""
    td = dates[dates >= pd.Timestamp(first_decision)]
    out = []
    for s in range(0, len(td), 25):
        if s + 24 >= len(td) or td[s + 24] > pd.Timestamp(last_end):
            break
        out.append((td[s], td[s + 24]))
    return out


def block_boot(d, B=10000, L=4, seed=20261018) -> np.ndarray:
    """p5_run_experiments.block_boot."""
    d = np.asarray(d, float)
    n = len(d)
    rng = np.random.default_rng(seed)
    k = int(np.ceil(n / L))
    m = np.empty(B)
    for b in range(B):
        st = rng.integers(0, n - L + 1, k)
        idx = (st[:, None] + np.arange(L)[None, :]).ravel()[:n]
        m[b] = d[idx].mean()
    return m


def pair(x: pd.DataFrame, a: str, b: str) -> dict:
    """Paired season difference a - b, p5's statistics; plus the sign in each half of the seasons."""
    d = (x[a] - x[b]).dropna()
    bs = block_boot(d.values, **BOOT)
    h = len(d) // 2
    return dict(pair=f"{a}-{b}", n=len(d), mean=d.mean(), median=d.median(), p10=d.quantile(.1), p90=d.quantile(.9),
                worst=d.min(), win_rate=(d > 0).mean(), ci90_lo=np.quantile(bs, .05), ci90_hi=np.quantile(bs, .95),
                p_one_sided=float((bs <= 0).mean()), mean_first_half=d.iloc[:h].mean(), mean_second_half=d.iloc[h:].mean())


def holm(ps) -> np.ndarray:
    ps = np.asarray(ps, float)
    o, adj, run = np.argsort(ps), np.empty(len(ps)), 0.0
    for r, i in enumerate(o):
        run = max(run, min(1.0, ps[i] * (len(ps) - r)))
        adj[i] = run
    return adj


def verdict(main: dict, placebo_means, warns: int, dq: int) -> dict:
    """The registration's rule for 'the graph factors add to F4'; every condition must hold."""
    k = len(placebo_means)
    p_placebo = (1 + sum(m >= main["mean"] for m in placebo_means)) / (1 + k)
    cond = dict(mean_positive=main["mean"] > 0, bootstrap=main["p_one_sided"] < 0.05, placebo=p_placebo < 0.05,
                both_halves=main["mean_first_half"] > 0 and main["mean_second_half"] > 0, no_warnings=warns == 0 and dq == 0)
    return dict(conditions=cond, p_placebo=p_placebo, passed=all(cond.values()))


# ------------------------------------------------------------------ real run
def sha(p) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def wide(long: pd.DataFrame, col: str, dates, codes, date_col="date") -> pd.DataFrame:
    w = long.pivot_table(index=date_col, columns="code", values=col, aggfunc="last")
    return w.reindex(index=dates, columns=codes)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rv", required=True, help="remediation_v1 folder (its ../../ must hold the repo-external inputs)")
    ap.add_argument("--placebo", type=int, default=40)
    ap.add_argument("--check-only", action="store_true")
    x = ap.parse_args()
    rv = Path(os.path.abspath(x.rv))  # not resolve(): it would follow a junction, and remediation_v1 finds its inputs from its own path
    OUT.mkdir(parents=True, exist_ok=True)
    reg = OUT / "PREREG_SHA256.txt"
    if not x.check_only:
        assert reg.exists(), "registration not frozen: write PREREG_SHA256.txt first"
        assert sha(PREREG) == reg.read_text().split()[0], "registration changed after it was frozen"
    log = open(OUT / ("check.log" if x.check_only else "run.log"), "w", encoding="utf-8")

    def say(*a):
        s = " ".join(str(v) for v in a)
        print(s, flush=True)
        log.write(s + "\n")
        log.flush()

    rvmod = load_rv(rv)
    load_market = rvmod("engine.data").load_market
    EngineConfig = rvmod("engine.decide").EngineConfig
    simulate = rvmod("engine.run").simulate

    t0 = time.time()
    md, _ = load_market("pit", "cash")
    dates, codes = md.dates, list(md.codes)
    elig = pd.DataFrame(md.eligible, index=dates, columns=codes)
    X = pd.concat(pd.read_parquet(f, columns=["date", "code"] + F4) for f in sorted(glob.glob(str(rv / "outputs/p3/handoff/predictors_*.parquet"))))
    L = pd.read_parquet(rv / "outputs/p3/handoff/labels.parquet")
    L = L[L["horizon"] == 5]
    fac = {n: wide(X, n, dates, codes) for n in F4}
    label = wide(L, "label", dates, codes)
    G = pd.read_parquet(GRAPH)
    for n in G3:
        fac[n] = wide(G, n, dates, codes, date_col="asof_date")
    folds = pd.read_csv(rv / "outputs/p3/fold_manifest.csv", encoding="utf-8-sig", dtype={"fold": str})
    folds = folds[folds["role"] == "formal"]
    ftab = pd.read_csv(rv / "outputs/p3/fold_factor_table.csv", encoding="utf-8-sig", dtype={"fold": str})
    f4_ic = ftab.set_index(["fold", "factor"])["IC5_train"]
    say("loaded", f"{time.time() - t0:.0f}s", "dates", len(dates), "codes", len(codes),
        "codes without graph export", len(set(codes) - set(G["code"])))

    # W2: our IC5 reproduces theirs for the F4 factors
    w2 = []
    for f in folds.itertuples():
        rows = train_mask(dates, f.cutoff)
        for n in F4:
            w2.append(dict(fold=f.fold, factor=n, gated=n in W2_GATED, train_rows=int(rows.sum()),
                           theirs=float(f4_ic.loc[(f.fold, n)]), ours=ic5(fac[n], label, elig, rows)))
    w2 = pd.DataFrame(w2)
    w2["diff"] = (w2["ours"] - w2["theirs"]).abs()
    w2["diff_x_rows"] = w2["diff"] * w2["train_rows"]  # constant across folds = the difference sits in the first fold's rows
    w2.to_csv(OUT / "W2_ic5_replication.csv", index=False, encoding="utf-8-sig")
    say("W2 max |IC5 diff| gated", w2.loc[w2["gated"], "diff"].max(), "| REV_YOY_Z (reported):",
        w2.loc[~w2["gated"], ["fold", "diff", "diff_x_rows"]].round(5).to_dict("records"))

    win = seasons(dates, *MAIN)

    def run(S, kw=None):
        c = EngineConfig(**{**dict(lam=1.0, n=22, robust_sell_failures=1), **(kw or {}), "buy_cost": 0.001425, "sell_cost": 0.004425})
        rows = []
        for a, b in win:
            o, _, st = simulate(md, S, a, b, c, dividend_mode="official", stop_on_dq=True)
            rows.append(dict(decision=a.date(), ret=o.nav_plus_pot.iloc[-1] / 1e9 - 1, warns=int(o.warns.max()),
                             dq=bool(st.disqualified), turnover=o.turnover.sum(), cost=o.cost.sum()))
        return pd.DataFrame(rows)

    # W1: our F4 and E0 season returns equal p5's
    SC, wtab = fold_scores(fac, label, elig, folds, f4_ic, {"F4": F4})
    ref = pd.read_csv(rv / "outputs/p5/seasons.csv", encoding="utf-8-sig")
    ref = ref[ref["window"] == "main_2020_2024"]
    zero = np.where(md.eligible, 0.0, np.nan)
    got = {"F4": run(SC["F4"].to_numpy()), "E0": run(zero, dict(lam=0.0))}
    w1 = []
    for k, g in got.items():
        r = ref[ref["strategy"] == k][["decision", "ret"]].astype({"decision": str})
        m = g.astype({"decision": str}).merge(r, on="decision", how="outer", suffixes=("", "_ref"))
        w1.append(dict(strategy=k, seasons=len(g), ref_seasons=len(r), matched=int(m[["ret", "ret_ref"]].notna().all(axis=1).sum()),
                       max_abs_diff=float((m["ret"] - m["ret_ref"]).abs().max())))
    w1 = pd.DataFrame(w1)
    w1.to_csv(OUT / "W1_season_replication.csv", index=False, encoding="utf-8-sig")
    say(w1.to_string(index=False))
    ok = ((w1["seasons"] == w1["ref_seasons"]) & (w1["matched"] == w1["ref_seasons"])).all() \
        and (w1["max_abs_diff"] < TOL_SEASON).all() and w2.loc[w2["gated"], "diff"].max() < TOL_IC
    say("replication", "PASS" if ok else "FAIL", f"{time.time() - t0:.0f}s")
    if x.check_only or not ok:
        return

    SC, wtab = fold_scores(fac, label, elig, folds, f4_ic, SETS)
    wtab.to_csv(OUT / "weights_by_fold.csv", index=False, encoding="utf-8-sig")
    res = {"F4": got["F4"], "E0": got["E0"]} | {k: run(S.to_numpy()) for k, S in SC.items()}
    test_rows = np.zeros(len(dates), bool)
    for f in folds.itertuples():
        test_rows |= np.asarray((dates >= pd.Timestamp(f.test_start)) & (dates <= pd.Timestamp(f.test_end)))
    rng = np.random.default_rng(SEED_PLACEBO)
    w_by_fold = wtab.pivot(index="fold", columns="factor", values="weight")
    placebo = []
    for k in range(x.placebo):
        pf = dict(fac) | {n: shuffle_within_dates(fac[n], elig, test_rows, rng) for n in G3}
        S = pd.DataFrame(np.nan, index=dates, columns=codes)
        for f in folds.itertuples():
            test = (dates >= pd.Timestamp(f.test_start)) & (dates <= pd.Timestamp(f.test_end))
            S.loc[test] = score({n: pf[n] for n in SETS["F4G"]}, elig, w_by_fold.loc[f.fold, SETS["F4G"]].to_dict()).loc[test]
        r = run(S.to_numpy())
        placebo.append(float((r["ret"] - res["F4"]["ret"]).mean()))
        say(f"placebo {k + 1}/{x.placebo} mean diff {placebo[-1]:+.5f} {time.time() - t0:.0f}s")

    seasons_df = pd.concat([v.assign(strategy=k) for k, v in res.items()], ignore_index=True)
    seasons_df.to_csv(OUT / "seasons.csv", index=False, encoding="utf-8-sig")
    piv = seasons_df.pivot(index="decision", columns="strategy", values="ret")
    prim = pair(piv, "F4G", "F4")
    sec = [pair(piv, k, "F4") for k in ("F4_tech", "F4_group", "F4_supply")]
    for s, p in zip(sec, holm([s["p_one_sided"] for s in sec])):
        s["p_holm"] = p
    extra = [pair(piv, "F4G", "E0"), pair(piv, "F4", "E0")]
    pd.DataFrame([prim] + sec + extra).to_csv(OUT / "pairs.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame({"draw": range(1, len(placebo) + 1), "mean_diff_vs_F4": placebo}).to_csv(OUT / "placebo.csv", index=False)
    g = res["F4G"]
    v = verdict(prim, placebo, int(g["warns"].max()), int(g["dq"].sum()))
    official = set(G.loc[G["in_official150"], "code"])
    cov = []
    for f in folds.itertuples():
        test = (dates >= pd.Timestamp(f.test_start)) & (dates <= pd.Timestamp(f.test_end))
        for n in G3:
            for o in (True, False):
                cols = [c for c in codes if (c in official) == o]
                e = elig.loc[test, cols]
                cov.append(dict(fold=f.fold, factor=n, in_official150=o,
                                share_of_eligible=float((fac[n].loc[test, cols].notna() & e).sum().sum() / max(e.sum().sum(), 1))))
    pd.DataFrame(cov).to_csv(OUT / "coverage_by_fold.csv", index=False, encoding="utf-8-sig")
    summary = dict(primary=prim, verdict=v, turnover_ratio=float(g["turnover"].mean() / res["F4"]["turnover"].mean()),
                   inputs={"graph_factors_wf_v1.parquet": sha(GRAPH), "wf_graph.py": sha(Path(__file__)), "registration": sha(PREREG)},
                   seconds=round(time.time() - t0))
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    say(json.dumps(summary, ensure_ascii=False, indent=1, default=float))


if __name__ == "__main__":
    main()

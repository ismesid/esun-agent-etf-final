"""F4 with tilt strength lambda=2 vs the current lambda=1, in remediation_v1's engine (預登記_F4_lambda2.md).

    py -3.14 -X utf8 wf_lambda2.py [--check-only]       (run from PowerShell; uses the junction path below)

Reuses the tested pieces of TZZ/圖譜特徵/wf_graph.py (score, seasons, pair, load_rv). Writes only to outputs/ here and to
D:\\esun-agent-fund\\lambda2_runs (the 10/19 dry-run with lambda=2, for the active-share check).
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "圖譜特徵"))
from wf_graph import F4, MAIN, load_rv, pair, score, seasons, wide  # noqa: E402

RV = Path(r"D:\esun-agent-fund\examination\remediation_v1")   # junction: remediation_v1 finds its inputs from this path
PREREG = HERE / "預登記_F4_lambda2.md"
OUT = HERE / "outputs"
VIEW = ("2024-12-31", "2026-10-14")
TOL = 1e-9


def sha(p) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def tail_share(x: pd.Series, e0: pd.Series, cut=0.03) -> float:
    return float(((x - e0) > cut).mean())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-only", action="store_true")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    if not a.check_only:
        reg = OUT / "PREREG_SHA256.txt"
        assert reg.exists() and sha(PREREG) == reg.read_text().split()[0], "registration missing or changed"
    rv = load_rv(RV)
    md, _ = rv("engine.data").load_market("pit", "cash")
    EngineConfig, simulate = rv("engine.decide").EngineConfig, rv("engine.run").simulate
    dates, codes = md.dates, list(md.codes)
    elig = pd.DataFrame(md.eligible, index=dates, columns=codes)
    X = pd.concat(pd.read_parquet(f, columns=["date", "code"] + F4) for f in sorted(glob.glob(str(RV / "outputs/p3/handoff/predictors_*.parquet"))))
    fac = {n: wide(X, n, dates, codes) for n in F4}
    folds = pd.read_csv(RV / "outputs/p3/fold_manifest.csv", encoding="utf-8-sig", dtype={"fold": str})
    ftab = pd.read_csv(RV / "outputs/p3/fold_factor_table.csv", encoding="utf-8-sig", dtype={"fold": str}).set_index(["fold", "factor"])["IC5_train"]
    S = pd.DataFrame(np.nan, index=dates, columns=codes)
    for f in folds.itertuples():          # formal folds 2020-2024 and the viewed 2025-26 fold, as p3 did
        test = (dates >= pd.Timestamp(f.test_start)) & (dates <= pd.Timestamp(f.test_end))
        S.loc[test] = score(fac, elig, {n: abs(float(ftab.loc[(f.fold, n)])) for n in F4}).loc[test]
    S = S.to_numpy()
    zero = np.where(md.eligible, 0.0, np.nan)

    def run(win, scores, lam, extra=0.0):
        c = EngineConfig(lam=lam, n=22, robust_sell_failures=1, buy_cost=0.001425 + extra, sell_cost=0.004425 + extra)
        rows = []
        for s0, s1 in win:
            o, _, st = simulate(md, scores, s0, s1, c, dividend_mode="official", stop_on_dq=True)
            rows.append(dict(decision=str(s0.date()), ret=o.nav_plus_pot.iloc[-1] / 1e9 - 1, warns=int(o.warns.max()),
                             dq=bool(st.disqualified), turnover=o.turnover.sum(), cost=o.cost.sum(), mean_n=o.n.mean()))
        return pd.DataFrame(rows)

    ref = pd.read_csv(RV / "outputs/p5/seasons.csv", encoding="utf-8-sig")
    wins = {"main_2020_2024": seasons(dates, *MAIN), "viewed_2025_2026": seasons(dates, *VIEW)}
    res, gate = {}, []
    for wn, win in wins.items():
        res[(wn, "F4")] = run(win, S, 1.0)
        res[(wn, "E0")] = run(win, zero, 0.0)
        for k in ("F4", "E0"):
            r = ref[(ref["window"] == wn) & (ref["strategy"] == k)][["decision", "ret"]].astype({"decision": str})
            m = res[(wn, k)].merge(r, on="decision", suffixes=("", "_ref"))
            gate.append(dict(window=wn, strategy=k, seasons=len(res[(wn, k)]), matched=len(m), max_abs_diff=float((m["ret"] - m["ret_ref"]).abs().max())))
    gate = pd.DataFrame(gate)
    gate.to_csv(OUT / "gate_replication.csv", index=False, encoding="utf-8-sig")
    print(gate.to_string(index=False))
    ok = ((gate["seasons"] == gate["matched"]) & (gate["max_abs_diff"] < TOL)).all()
    print("gate", "PASS" if ok else "FAIL")
    if a.check_only or not ok:
        return

    for wn, win in wins.items():
        res[(wn, "F4_lambda2")] = run(win, S, 2.0)
    res[("main_cost+0.3%", "F4")] = run(wins["main_2020_2024"], S, 1.0, 0.003)
    res[("main_cost+0.3%", "F4_lambda2")] = run(wins["main_2020_2024"], S, 2.0, 0.003)
    rows = pd.concat([v.assign(window=w, strategy=s) for (w, s), v in res.items()], ignore_index=True)
    rows.to_csv(OUT / "seasons.csv", index=False, encoding="utf-8-sig")

    stats = {}
    for wn in ("main_2020_2024", "viewed_2025_2026"):
        piv = rows[rows["window"] == wn].pivot(index="decision", columns="strategy", values="ret")
        p = pair(piv, "F4_lambda2", "F4")
        stats[wn] = dict(pair=p, tail_share_gt3pct=dict(F4=tail_share(piv["F4"], piv["E0"]), F4_lambda2=tail_share(piv["F4_lambda2"], piv["E0"])),
                         p10_p90={k: [float(piv[k].quantile(.1)), float(piv[k].quantile(.9))] for k in ("E0", "F4", "F4_lambda2")},
                         lambda2_vs_E0=pair(piv, "F4_lambda2", "E0"), F4_vs_E0=pair(piv, "F4", "E0"))
    pc = rows[rows["window"] == "main_cost+0.3%"].pivot(index="decision", columns="strategy", values="ret")
    cost_mean = float((pc["F4_lambda2"] - pc["F4"]).mean())
    g = rows[(rows["window"] == "main_2020_2024") & (rows["strategy"] == "F4_lambda2")]

    # active share on the 10/19 dry-run with lambda=2 (same cache and ETF snapshot as the lambda=1 run)
    D = rv("live.daily")
    D.CFG = EngineConfig(lam=2.0, n=22, robust_sell_failures=1)
    r = D.run("2026-10-19", first_day=True, offline=True, out_root=r"D:\esun-agent-fund\lambda2_runs")
    as_min = min(r.get("active_share_min", {"none": 0.0}).values())
    selfcheck_ok = all(c["ok"] for c in r.get("self_check", [])) and r["status"] in ("OK", "DEGRADED")

    m = stats["main_2020_2024"]
    cond = {"1_mean_diff>=0": m["pair"]["mean"] >= 0, "2_no_warnings_no_dq": int(g["warns"].max()) == 0 and int(g["dq"].sum()) == 0,
            "3_worst_diff>=-3pp": m["pair"]["worst"] >= -0.03,
            "4_tail_share_higher": m["tail_share_gt3pct"]["F4_lambda2"] > m["tail_share_gt3pct"]["F4"],
            "5_cost+0.3%_mean_diff>=0": cost_mean >= 0, "6_AS>=0.20_and_selfcheck": as_min >= 0.20 and selfcheck_ok}
    summary = dict(conditions=cond, adopt=all(cond.values()), stats=stats, cost_plus_0p3_mean_diff=cost_mean,
                   dryrun_1019=dict(status=r["status"], active_share_min=r.get("active_share_min"), n_orders=r.get("n_orders"),
                                    est_cash_ratio=r.get("est_cash_ratio"), selfcheck_ok=selfcheck_ok),
                   turnover_cost=rows.groupby(["window", "strategy"])[["ret", "turnover", "cost", "warns", "mean_n"]].mean().round(6).reset_index().to_dict("records"),
                   inputs={"registration": sha(PREREG), "wf_lambda2.py": sha(__file__)})
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1, default=float))


if __name__ == "__main__":
    main()

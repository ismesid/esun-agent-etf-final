"""
Phase 4: 真實 ETF 快照 (2026-10-15/16) 下的 AS 診斷與合法性投影。
 - 組合: 新引擎 N=22、官方模式, 2026-07-31 決策起 (2026-08 起股票池 = 官方 150), 每日收盤持股權重
     F4 固定四因子 (walk-forward 2025–26 折權重)、V3_WF、λ=0 基準
 - AS: 三算法 × 30 檔 ETF; 每日最小值、對應 ETF、連續 <15% 天數。⚠ 對 10/16 以前的日子套用同一份快照 = 非時點診斷
 - 投影: 最後一日 (2026-10-14) 目標組合 → project(buffer=0.20, 三算法取最嚴) → 調整前後最小 AS、移轉權重、可行性
輸出 outputs/p4/as_daily.csv, outputs/p4/as_last_day_by_etf.csv, outputs/p4/projection_last_day.json
"""
import os, sys, json, numpy as np, pandas as pd
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.engine.data import load_market
from src.engine.run import simulate
from src.engine.decide import EngineConfig, target_weights
from src.engine.snapshot import build_asof_snapshot
from src.compliance.active_share import benchmarks_from_snapshot, as_table, METHODS, consecutive_breach
from src.compliance.projection import project
OUT = os.path.join(RV, "outputs", "p4")
md, P = load_market("pit", "cash")
W = pd.read_pickle(os.path.join(RV, "outputs", "p3", "wf_scores.pkl"))["scores"]
snap = pd.read_csv(os.path.join(OUT, "etf_holdings_snapshot.csv"), dtype={"code": str, "etf": str})
benches, q = benchmarks_from_snapshot(snap, "2026-10-17")
q.to_csv(os.path.join(OUT, "etf_snapshot_quality.csv"), index=False)
zero = np.where(md.eligible, 0.0, np.nan)
SETS = {"F4": (W["F4"], 1.0), "V3_WF": (W["V3_WF"], 1.0), "lambda0": (zero, 0.0)}
rows, last = [], {}
for nm, (S, lam) in SETS.items():
    out, _, st = simulate(md, S, "2026-07-31", "2026-10-14", EngineConfig(n=22, lam=lam), keep_weights=True)
    for d, r in out.iterrows():
        t = as_table(r["weights"], benches)
        for m in METHODS:
            k = t[m].idxmin(); rows.append(dict(portfolio=nm, date=d.date(), method=m, min_as=t[m].min(), min_etf=t.etf[k], n=r["n"]))
    last[nm] = out.iloc[-1]["weights"]
A = pd.DataFrame(rows); A.to_csv(os.path.join(OUT, "as_daily.csv"), index=False)
summ = A.groupby(["portfolio", "method"]).agg(min_as_min=("min_as", "min"), min_as_median=("min_as", "median"),
                                               days_below_15=("min_as", lambda v: int((v < 0.15).sum())), days_below_20=("min_as", lambda v: int((v < 0.20).sum())),
                                               most_binding_etf=("min_etf", lambda v: v.value_counts().index[0]))
summ["max_consecutive_below_15"] = [consecutive_breach(A[(A.portfolio == p) & (A.method == m)].min_as, 0.15)[0] for p, m in summ.index]
summ.to_csv(os.path.join(OUT, "as_summary.csv")); print(summ.to_string())
L = pd.concat([as_table(w, benches).assign(portfolio=nm) for nm, w in last.items()]); L.to_csv(os.path.join(OUT, "as_last_day_by_etf.csv"), index=False)
# 投影: 最後決策日的 F4 目標權重
i = md.idx("2026-10-14"); sn = build_asof_snapshot(md, i, W["F4"], "2026-10-15")
tw, _ = target_weights(sn, [], EngineConfig(n=22))
w0 = {md.codes[j]: float(x) for j, x in tw.items()}
elig = {md.codes[j] for j in np.where(sn.eligible & md.member[i])[0]}
scores = {md.codes[j]: float(W["F4"][i, j]) for j in range(len(md.codes)) if np.isfinite(W["F4"][i, j])}
res = {}
for nm, w in [("F4_target_2026-10-14", w0), ("lambda0_held_2026-10-14", last["lambda0"])]:
    r = project(dict(w), benches, scores, elig, buffer=0.20)
    moved = {c: round(r["weights"].get(c, 0) - w.get(c, 0), 4) for c in set(w) | set(r["weights"]) if abs(r["weights"].get(c, 0) - w.get(c, 0)) > 1e-9}
    res[nm] = dict(feasible=r["feasible"], initial_min_as=r["initial_min_as"], final_min_as=r["min_as"], binding=r["binding"], iterations=r["iterations"],
                   reason=r.get("reason"), n_before=len(w), n_after=len([c for c, x in r["weights"].items() if x > 0]), weight_changes=moved,
                   turnover_of_projection=sum(abs(v) for v in moved.values()) / 2)
json.dump(res, open(os.path.join(OUT, "projection_last_day.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
for k, v in res.items(): print(k, {x: v[x] for x in v if x != "weight_changes"})
# 對照: 舊規則 (前 10 大、20%) — 只為說明 1005 更新的影響
old = []
for nm, (S, lam) in SETS.items():
    out, _, _ = simulate(md, S, "2026-07-31", "2026-10-14", EngineConfig(n=22, lam=lam), keep_weights=True)
    for d, r in out.iterrows():
        t = as_table(r["weights"], benches, k=10)
        for m in METHODS: old.append(dict(portfolio=nm, date=d.date(), method=m, min_as=t[m].min()))
O = pd.DataFrame(old)
o = O.groupby(["portfolio", "method"]).min_as.agg(["min", "median", lambda v: int((v < 0.20).sum())]); o.columns = ["min", "median", "days_below_20_old_rule"]
o.to_csv(os.path.join(OUT, "as_summary_old_rule_top10_20pct.csv")); print(o.to_string())

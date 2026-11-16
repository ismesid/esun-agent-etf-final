"""
Phase 0 基線重現 (唯讀匯入審計重現副本的 compbt 與第二輪 exante_sim):
 B1 原 compbt: v3 折外分數 (R["S_cv"], λ, N) 2018-07-04..2024-12-31 → 年化、受限市值加權超額; 對照 v3_strategies.csv 報告值
 B2 exante_sim (第二輪): N=20/22, band=10%, 2018-08-01..2024-12-31 → 年化、超額、警告、無效日
所有數字標為「本次實跑」。舊報告數字另列欄位 reported_*。
用法: PYTHONDONTWRITEBYTECODE=1 python p0_baseline.py
"""
import os, sys, json, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); RV = os.path.dirname(HERE); ROOT = os.path.abspath(os.path.join(RV, "..", ".."))
V3 = os.path.join(ROOT, "examination", "audit_inlcude_bloombreg", "repro", "factor_research", "inlcude_bloombreg", "v3_比賽回測")
X2 = os.path.join(ROOT, "examination", "audit_inlcude_bloombreg_2ndo", "scripts")
ORIG_V3 = os.path.join(ROOT, "factor_research", "inlcude_bloomberg", "v3_比賽回測")
OUT = os.path.join(RV, "outputs")
sys.path.insert(0, V3); sys.path.insert(0, X2); os.chdir(V3)
import compbt as CB, funnel_config as C, exante_sim as X
from common import inp, eligible
P = pd.read_pickle(inp("panel.pkl")); R = pd.read_pickle("funnel_result.pkl")
EL = eligible(P, next_day=False, universe=C.UNIVERSE).to_numpy(); m = CB.Market(P, EL); BM = R["BM"]
ann = lambda r: (1 + r).prod() ** (252 / len(r)) - 1
rep = pd.read_csv(os.path.join(ORIG_V3, "v3_strategies.csv"), encoding="utf-8-sig").set_index("strategy")
rows = []
bt = CB.run(m, R["S_cv"], "2018-07-01", "2024-12-31", R["LAM"], R["N"]); x = bt.join(BM, how="inner")
r0 = rep.loc["v3 主要因子 (折外)"]
rows.append(dict(id="B1_compbt_v3_cv", engine="compbt (原, 隔日 VWAP 定張數)", start=str(bt.index[0].date()), end=str(bt.index[-1].date()),
                 days=len(bt), ann=ann(x.ret), ex_capw=ann(x.ret) - ann(x.capw), turnover=bt.turnover.sum() * 252 / len(bt),
                 warns=np.nan, invalid_days=np.nan, reported_ann=r0["年化報酬"], reported_ex_capw=r0["超額_受限市值加權"]))
for n in (20, 22):
    b = X.run(m, P, R["S_cv"], "2018-08-01", "2024-12-31", 1.0, n, C, CB, band=0.10); y = b.join(BM, how="inner")
    rows.append(dict(id=f"B2_exante_N{n}", engine="exante_sim (第二輪; dividend=reinvest 預設)", start=str(b.index[0].date()), end=str(b.index[-1].date()),
                     days=len(b), ann=ann(y.ret), ex_capw=ann(y.ret) - ann(y.capw), turnover=b.turnover.sum() * 252 / len(b),
                     warns=int(b.warns.max()), invalid_days=int((~b.valid).sum()), reported_ann=np.nan, reported_ex_capw=np.nan))
D = pd.DataFrame(rows); D["source"] = "本次實跑 2026-10-18"
D.to_csv(os.path.join(RV, "baseline_metrics.csv"), index=False, encoding="utf-8-sig")
print(D.to_string())
print("LAM", R["LAM"], "N", R["N"], "keys", list(R.keys()))

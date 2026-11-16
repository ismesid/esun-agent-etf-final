"""
截斷不變性: 把 cutoff (2021-12-31) 之後的所有 IC / 分組報酬 / 自相關 / 截面相關 / 標籤 / 因子排名設為 NaN,
重跑 walk-forward 的 2022 折 (第 3–4 關 + 內層第 5 關 + 主要因子規則 + MOM 判斷) → 最終因子與權重須與未截斷完全相同。
(測試期分數 = f(最終因子, 權重, 測試日排名), 因此選擇相同 ⇒ 分數相同; 另直接比對分數)
輸出 outputs/p3/truncation_check.json
"""
import os, sys, json, numpy as np, pandas as pd
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.engine.data import V3R
CUT, A, B = "2021-12-31", "2022-01-01", "2022-12-31"
code = open(os.path.join(RV, "scripts", "p3_walkforward.py"), encoding="utf-8").read()
pre = code.split("FIXED = {")[0]                         # 載入 + 函式定義 (不跑折)
pre = pre.replace('LOG = open(os.path.join(OUT, "p3_walkforward.log"), "w", encoding="utf-8")', 'LOG = open(os.devnull, "w")')


def run(truncate):
    g_ = {"__file__": os.path.join(RV, "scripts", "p3_walkforward.py"), "__name__": "trunc"}
    src = pre
    if truncate:   # 在 exec 頂部條件區塊 (計算 TT) 之前遮掉未來
        hook = '''
_cut = dates > pd.Timestamp("%s")
for _k in list(IC): IC[_k] = IC[_k].copy(); IC[_k].loc[_cut] = np.nan
Q = Q.copy(); Q[_cut] = np.nan
AC5 = AC5.copy(); AC5.loc[_cut] = np.nan
CORR = CORR.copy(); CORR[np.asarray(pd.DatetimeIndex(CD) > pd.Timestamp("%s"))] = np.nan
L5R = L5R.copy(); L5R[_cut] = np.nan; LAB5 = LAB5.copy(); LAB5[_cut] = np.nan
_RK_full = {n: RK[n].copy() for n in RK}
for n in RK: RK[n] = RK[n].copy(); RK[n][_cut] = np.nan
''' % (CUT, CUT)
        src = src.replace("exec(blk)", hook + "exec(blk)")
    exec(src, g_)
    e = g_
    train, ci = e["train_mask"](CUT)
    g = e["run_gates"](train, detail=True)
    freq, signc, need, _, blocks = e["inner_gate5"](train)
    main, how, info = e["pick_main_wf"](g, train, freq, signc, need)
    keep, A_, Bs, mstat = e["mom_decision"](main, g, train, blocks)
    final = Bs if keep else A_
    if truncate:
        for n in e["RK"]: e["RK"][n] = e["_RK_full"][n]
    test = (e["dates"] >= A) & (e["dates"] <= B)
    sg = g["sign"].copy(); sg[e["C"].MOM_NAME] = 1.0 if np.isnan(sg.get(e["C"].MOM_NAME, np.nan)) else sg[e["C"].MOM_NAME]
    S = e["score_from"](final, sg, g["weight"], test)
    return final, {n: float(g["weight"][n]) for n in final}, S[test]


f0, w0, s0 = run(False); f1, w1, s1 = run(True)
both = np.isfinite(s0) & np.isfinite(s1)
res = dict(cutoff=CUT, final_full=f0, final_truncated=f1, same_final_factors=f0 == f1,
           max_abs_weight_diff=max(abs(w0[n] - w1.get(n, np.nan)) for n in w0) if w0 else 0.0,
           max_abs_score_diff=float(np.nanmax(np.abs(s0[both] - s1[both]))) if both.any() else 0.0,
           same_nan_pattern=bool((np.isfinite(s0) == np.isfinite(s1)).all()))
json.dump(res, open(os.path.join(RV, "outputs", "p3", "truncation_check.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(res)

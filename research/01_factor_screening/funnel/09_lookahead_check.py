"""
Step 9: 前視 (look-ahead) 檢查 — 把所有資料截在 CUTOFF, 在 chk/ 資料夾重算全部因子, 和用完整資料算的值比對。
因子若只用 d 日以前的資料, 兩者在截斷日以前必須相同 (容許浮點誤差、平手時取極值位置不同)。
用法: python 09_lookahead_check.py ..\\tej_export [CUTOFF=2023-06-30]
輸出: lookahead_check.csv (每個因子: 比對格數、差異 > 1e-3 的格數、比例)
"""
import os, sys, subprocess, numpy as np, pandas as pd
from common import load_factors

SRC = sys.argv[1] if len(sys.argv) > 1 else "../tej_export"
CUT = sys.argv[2] if len(sys.argv) > 2 else "2023-06-30"
here = os.path.abspath(os.path.dirname(__file__)); chk = os.path.join(here, "chk")
os.makedirs(chk, exist_ok=True)

P = pd.read_pickle("panel.pkl")
T = {k: (v.loc[:CUT] if hasattr(v, "loc") else v) for k, v in P.items()}
Fa = T["adj_factor"]; Fa = Fa / Fa.ffill().iloc[-1]; T["adj_factor"] = Fa        # 截斷後以最後一天重新正規化
for c in ["open", "high", "low", "close", "vwap"]:
    T["a" + c] = T[c] * Fa
T["avolume"] = T["vol_k"] * 1000 / Fa
pd.to_pickle(T, os.path.join(chk, "panel.pkl"))
inst = pd.read_pickle("inst_long.pkl"); inst[inst.date <= CUT].to_pickle(os.path.join(chk, "inst_long.pkl"))

env = dict(os.environ, PYTHONPATH=here)
for cmd in [["02_factors.py", "panel.pkl", "factors.pkl"], ["02b_inst_factors.py"],
            ["02c_revenue_factors.py", os.path.abspath(SRC)], ["02d_prior_factors.py"]]:
    subprocess.run([sys.executable, os.path.join(here, cmd[0])] + cmd[1:], cwd=chk, env=env, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

A = load_factors()
cwd = os.getcwd(); os.chdir(chk); B = load_factors(); os.chdir(cwd)
idx = B["SIZE"].index
check_days = list(idx[-250::10]) + [idx[-1]]
rows = []
for k in A:
    a = A[k].loc[check_days].astype(float); b = B[k].loc[check_days].astype(float)
    m = a.notna() & b.notna()
    diff = (a - b).abs() / (a.abs() + 1e-3)
    rows.append({"factor": k, "cells": int(m.sum().sum()), "diff_cells": int((diff[m] > 1e-3).sum().sum()),
                 "nan_mismatch": int((a.notna() != b.notna()).sum().sum())})
R = pd.DataFrame(rows); R["diff_share"] = R.diff_cells / R.cells.clip(lower=1)
R.to_csv("lookahead_check.csv", index=False, encoding="utf-8-sig")
print("截斷日", CUT, "比對", int(R.cells.sum()), "格; 差異格", int(R.diff_cells.sum()),
      f"({R.diff_cells.sum() / R.cells.sum():.4%}); 缺值不一致", int(R.nan_mismatch.sum()))
print(R[R.diff_cells > 0].sort_values("diff_cells", ascending=False).head(10).to_string(index=False))

"""附錄 A 風險報酬（PLAN_v2 §6，描述）：實盤 15 日 vs 開發期每季前 15 日（同單位）。
實盤：analysis/progress_report_2/01_performance/outputs/benchmarks_daily.csv（01 對帳 NAV；m＝ret_e0）。
開發：data/derived/final_report/e3e4/dev_daily.csv 的 F4、E0。「E0 跌幅相近」＝前 15 日 E0 累積報酬最接近實盤的 10 季。
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lib"))
import bridge as B

OUT = os.path.join(B.OUT, "a"); os.makedirs(OUT, exist_ok=True)
live = pd.read_csv(os.path.join(B.ROOT, "analysis", "progress_report_2", "01_performance", "outputs", "benchmarks_daily.csv"), parse_dates=["date"])
live = live[live.date <= "2026-11-16"]


def cap(r, m):
    up, dn = m > 0, m < 0
    Cp = r[up].sum() / m[up].sum() if up.sum() and abs(m[up].sum()) > 1e-4 else np.nan
    Cm = r[dn].sum() / m[dn].sum() if dn.sum() and abs(m[dn].sum()) > 1e-4 else np.nan
    return dict(Cplus=Cp, Cminus=Cm, spread=Cp - Cm, ratio=Cp / Cm if Cm and np.isfinite(Cm) and Cm > 0.05 else np.nan,
                ret=(1 + r).prod() - 1, e0=(1 + m).prod() - 1, up_days=int(up.sum()), down_days=int(dn.sum()))


L = cap(live.ret_ours.to_numpy(), live.ret_e0.to_numpy()); L["days"] = len(live)
D = pd.read_csv(os.path.join(B.OUT, "e3e4", "dev_daily.csv"), parse_dates=["date"])
R = D.pivot_table(index=["season", "date"], columns="strategy", values="r")
rows = []
for s, g in R.groupby(level=0):
    g = g.iloc[:15]
    rows.append(dict(season=s, **cap(g["F4"].to_numpy(), g["E0"].to_numpy())))
H = pd.DataFrame(rows)
H["near_live_e0"] = H.e0.sub(L["e0"]).abs().rank() <= 10
pct = {k: float((H[k] <= L[k]).mean()) for k in ("Cplus", "Cminus", "spread", "ret")}
pct_near = {k: float((H.loc[H.near_live_e0, k] <= L[k]).mean()) for k in ("Cplus", "Cminus", "spread", "ret")}
# 賽季層（24 日）：獲利季比例、平均賺／賠、Profit Factor
S = pd.read_csv(os.path.join(B.OUT, "e3e4", "dev_seasons.csv"))
sea = []
for nm in ("F4", "E0"):
    r = S[S.strategy == nm].ret
    sea.append(dict(strategy=nm, seasons=len(r), win_share=(r > 0).mean(), avg_win=r[r > 0].mean(), avg_loss=r[r < 0].mean(),
                    payoff=r[r > 0].mean() / -r[r < 0].mean(), profit_factor=r[r > 0].sum() / -r[r < 0].sum()))
H.to_csv(os.path.join(OUT, "dev_first15.csv"), index=False, encoding="utf-8-sig")
out = pd.DataFrame([dict(kind="live_15d", **L), dict(kind="dev_first15_median", **H.drop(columns=["season", "near_live_e0"]).median()),
                    dict(kind="live_percentile_in_dev", **pct), dict(kind="live_percentile_in_near10", **pct_near)])
out.to_csv(os.path.join(OUT, "a_capture.csv"), index=False, encoding="utf-8-sig")
pd.DataFrame(sea).to_csv(os.path.join(OUT, "a_seasons.csv"), index=False, encoding="utf-8-sig")
print(out.round(4).to_string()); print(pd.DataFrame(sea).round(4).to_string())
print("near-live seasons E0 15d:", H.loc[H.near_live_e0, "e0"].round(3).tolist())

"""修訂一 §2：ref_series_noise（整年度事件數判定，含前視）的直接暴露統計。
持股＝事件日前一個結算日收盤後的持股。python x_corpaction_exposure.py dev|val|test
"""
import os, sys
import pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lib"))
import bridge as B

STAGE = sys.argv[1] if len(sys.argv) > 1 else "dev"
B.set_stage(STAGE)
ev = pd.read_csv(os.path.join(B.REM_OUT, "p2_corpaction_events.csv"), dtype={"code": str}, parse_dates=["date"])
ev = ev[(ev.type == "ref_series_noise") & (ev.date <= B.data_end())]
rows = []
def expo(held_by_date, tag, season=None):
    d = held_by_date.sort_index()
    for r in ev.itertuples():
        prev = d[d.index < r.date]
        if len(prev) == 0 or (season is not None and r.date > d.index.max()):
            continue
        if r.code in str(prev.iloc[-1]).split(";"):
            rows.append(dict(series=tag, season=season, date=r.date.date(), code=r.code))
c = pd.read_csv(os.path.join(B.OUT, f"e0_continuous_v3_{B.data_end().date()}_log.csv"), index_col=0, parse_dates=True)
expo(c["held"], "連續E0")
D = pd.read_csv(os.path.join(B.OUT, "e3e4", f"{STAGE}_daily.csv"), parse_dates=["date"], dtype={"held": str})
for (nm, s), g in D.groupby(["strategy", "season"]):
    expo(g.set_index("date")["held"], nm, s)
X = pd.DataFrame(rows)
os.makedirs(os.path.join(B.OUT, "x"), exist_ok=True)
X.to_csv(os.path.join(B.OUT, "x", f"corpaction_exposure_{STAGE}.csv"), index=False, encoding="utf-8-sig")
series = ["連續E0"] + sorted(D.strategy.unique())
if len(X):
    summ = X.groupby("series").agg(events=("code", "size"), stocks=("code", "nunique"), seasons=("season", "nunique"))
else:
    summ = pd.DataFrame(columns=["events", "stocks", "seasons"])
summ = summ.reindex(series).fillna(0).astype(int)
summ.to_csv(os.path.join(B.OUT, "x", f"corpaction_exposure_{STAGE}_summary.csv"), encoding="utf-8-sig")
print("ref_series_noise events in range:", len(ev)); print(summ.to_string())

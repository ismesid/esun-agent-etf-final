"""
Step 12: 訓練窗口長度實驗 (因子篩選改善方向.md 最後一節) — 判定規則事前寫死

評估月份: 2022-01 ~ 2024-12 (36 個月), 終審窗不碰
每個月: 只用該月之前、扣掉 PURGE 的資料, 分別用 1 年 / 2 年 / 3 年 / 擴張窗 (2018-07 起) 跑漏斗第 3–4 關
        → 漏斗因子 rank-z 加權分數 → 當月逐日分數 rank IC (5 日) 的平均
判定: 各短窗口與擴張窗逐月配對差, Newey-West 標準誤 (lag 3);
      差 / SE > 2 才改用短窗口 (多個符合取 t 最大者); 分不出來就用擴張窗
"""
import numpy as np, pandas as pd

src = open("11_funnel.py", encoding="utf-8").read().split("# ------------------------------------------------------------------ 開發期")[0]
exec(src)

WIN = {"1年": 252, "2年": 504, "3年": 756, "擴張窗": None}
months = sorted(set(dates[(dates >= "2022-01-01") & (dates <= "2024-12-31")].to_period("M")))
rows = []
for mth in months:
    test = dates.to_period("M") == mth
    t_start = np.where(test)[0][0]
    for wn, w in WIN.items():
        hi = t_start - C.PURGE
        lo = 0 if w is None else max(hi - w, 0)
        train = np.zeros(T, bool); train[lo:hi] = True
        train &= dates >= C.DEV[0]
        g = run_gates(train)
        S = score_from(g["selected"], g["sign"], g["weight"], test)
        ic, _ = score_ic(S, test)
        rows.append({"month": str(mth), "window": wn, "IC5": ic, "n_selected": len(g["selected"])})
    print(mth, round(time.time() - t0), "s", flush=True)
W = pd.DataFrame(rows)
piv = W.pivot(index="month", columns="window", values="IC5").fillna(0.0)   # 沒選出任何因子 = 沒有排序能力, IC 視為 0
out = []
for wn in ["1年", "2年", "3年"]:
    d = (piv[wn] - piv["擴張窗"]).to_numpy()
    m = d.mean(); e = d - m; n = len(d); v = e @ e / n
    for k in range(1, 4): v += 2 * (1 - k / 4) * (e[k:] @ e[:-k]) / n
    se = np.sqrt(v / n)
    out.append({"window": wn, "平均IC5": piv[wn].mean(), "擴張窗平均IC5": piv["擴張窗"].mean(), "差": m, "NW_SE": se, "t": m / se})
O = pd.DataFrame(out)
win = O[O.t > 2]
decision = win.sort_values("t").iloc[-1].window if len(win) else "擴張窗"
O["判定"] = ["採用" if r.window == decision else "" for r in O.itertuples()]
W.to_csv("window_experiment_monthly.csv", index=False, encoding="utf-8-sig")
O.to_csv("window_experiment.csv", index=False, encoding="utf-8-sig")
print(O.round(4).to_string()); print("判定:", decision)

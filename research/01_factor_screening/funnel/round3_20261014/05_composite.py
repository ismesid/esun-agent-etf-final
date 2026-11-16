"""
Step 5: 合成檢查 (不是最終模型, 只是確認選出的因子組合起來在比賽條件下有沒有東西)
  合成分數 = 各因子(乘上 IC 方向) 截面排名的平均
  Top-20 等權, 每 5 日調倉, 緩衝: 已持有且排名仍在前 BUF 名就不賣 (降低換手)
  成本: 買 0.1425%, 賣 0.1425% + 0.3%
"""
import numpy as np, pandas as pd

P = pd.read_pickle("panel.pkl"); from common import load_factors, load_meta
F = load_factors()
R = pd.read_csv("factor_eval_all.csv").set_index("factor")
AV = P["avwap"]; halt = P["halt"].fillna(1) > 0
age = P["listed"].cumsum()
elig = (age >= 120) & (~halt) & (~halt.shift(-1, fill_value=True))
dates = AV.index
BUY, SELL = 0.001425, 0.001425 + 0.003

def composite(names):
    s = None
    for n in names:
        r = (F[n].astype(float) * R.loc[n, "sign"]).where(elig).rank(axis=1, pct=True)
        s = r if s is None else s.add(r, fill_value=0)
    cnt = sum(F[n].where(elig).notna().astype(int) for n in names)
    return (s / cnt).where(cnt >= len(names) * 0.7)

def backtest(score, n=20, step=5, buf=20):
    hold = AV.shift(-1 - step) / AV.shift(-1) - 1
    out, prev = [], set()
    for i in range(0, len(dates) - step - 1, step):
        sc = score.iloc[i].dropna()
        if len(sc) < 60: prev = set(); continue
        order = sc.sort_values(ascending=False).index
        keep = [s for s in order[:buf] if s in prev]
        new = [s for s in order if s not in keep][: n - len(keep)]
        pick = set(keep) | set(new)
        r = hold.iloc[i]
        port = r[list(pick)].mean(); univ = r[sc.index].mean()
        sold = len(prev - pick) / n if prev else 0
        bought = len(pick - prev) / n
        cost = sold * SELL + bought * BUY
        out.append((dates[i], port, univ, port - cost, sold))
        prev = pick
    return pd.DataFrame(out, columns=["date", "port", "univ", "net", "to"]).set_index("date")

def summ(bt, a, b, step=5):
    x = bt.loc[a:b]
    k = 252 / step
    ex = x.net - x.univ
    nav = (1 + x.net).cumprod()
    mdd = float((nav / nav.cummax() - 1).min())
    return dict(net_ann=(1 + x.net).prod() ** (k / len(x)) - 1, univ_ann=(1 + x.univ).prod() ** (k / len(x)) - 1,
                excess_ann=ex.mean() * k, excess_IR=ex.mean() / ex.std() * np.sqrt(k), mdd=mdd,
                turnover=x.to.mean(), hit=(ex > 0).mean())

slow = R.index[R.selected == "SLOW"].tolist()
fast = R.index[R.selected == "FAST"].tolist()
bias = set(R.index[R.bias_flag])
slow_nb = [f for f in slow if f not in bias]
sets = {"SLOW": slow, "SLOW_無偏誤旗標": slow_nb, "FAST": fast, "SLOW+FAST": slow + fast}
PER = {"P1 2018-22": ("2018-07-01", "2022-12-31"), "P2 2023-24": ("2023-01-01", "2024-12-31"),
       "P3 2025-26": ("2025-01-01", "2026-12-31")}
rows = []
for nm, fs in sets.items():
    for buf in [20, 40]:
        bt = backtest(composite(fs), buf=buf)
        for p, (a, b) in PER.items():
            rows.append(dict(set=nm, n_factors=len(fs), buffer=buf, period=p, **summ(bt, a, b)))
T = pd.DataFrame(rows)
T.to_csv("composite_check.csv", index=False, encoding="utf-8-sig")
pd.set_option("display.width", 200)
print(T.round(3).to_string())

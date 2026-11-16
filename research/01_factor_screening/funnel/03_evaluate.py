"""
Step 3: 因子評估 (比賽口徑)

時間軸: d 日收盤後算因子 → d+1 日 08:55 前提交 → d+1 日以成交均價(VWAP) 成交
Label  fwd_h(d) = adj_vwap[d+1+h] / adj_vwap[d+1] - 1

股票池(每日): 當時的前 150 大 (時點正確, common.eligible)、已上市滿 120 個交易日、d 日與 d+1 日都沒停牌
期間:  P1 2018-07~2022 (主要選擇期), P2 2023~2024 (驗證), P3 2025~2026-10 (最近, 只看不選)

指標:
  RankIC (Spearman) 對 h = 1, 5, 10, 20;  ICIR = mean/std;  t = mean/std*sqrt(N/h)
  AC5: 因子排名 5 日自相關 (越高換手越低)
  Top-20 回測: 依 P1+P2 的 IC 方向, 每 5 日調倉, 等權 20 檔, VWAP 成交,
               手續費 0.1425% x2 + 證交稅 0.3% → 來回 0.585%;  報 年化超額報酬(對等權股票池) 淨額
"""
import sys, numpy as np, pandas as pd

P = pd.read_pickle("panel.pkl")
from common import load_factors, load_meta
F = load_factors()
meta = load_meta()

AV = P["avwap"]
halt = P["halt"].fillna(1) > 0
dates = AV.index
age = P["listed"].cumsum()
from common import eligible
elig = eligible(P)   # 時點正確股票池 (見 common.py)

H_LIST = [1, 5, 10, 20]
buy = AV.shift(-1)
LBL = {h: (AV.shift(-1 - h) / buy - 1).where(elig) for h in H_LIST}

PER = {
    "P1": ("2018-07-01", "2022-12-31"),
    "P2": ("2023-01-01", "2024-12-31"),
    "P3": ("2025-01-01", "2026-12-31"),
}
SEL = ("2018-07-01", "2024-12-31")   # 選擇用 (P1+P2)

def rank_rows(x):
    return x.rank(axis=1)

def row_corr(a, b):
    a = a.sub(a.mean(1), axis=0); b = b.sub(b.mean(1), axis=0)
    return (a * b).sum(1) / np.sqrt((a * a).sum(1) * (b * b).sum(1))

def rank_ic(f, lbl):
    m = f.notna() & lbl.notna()
    n = m.sum(1)
    ic = row_corr(rank_rows(f.where(m)), rank_rows(lbl.where(m)))
    return ic.where(n >= 30)

LBL_R = None

def stats(ic, h, a, b):
    x = ic.loc[a:b].dropna()
    if len(x) < 50:
        return np.nan, np.nan, np.nan
    m, s = x.mean(), x.std()
    return m, m / s, m / s * np.sqrt(len(x) / h)

COST = 0.001425 * 2 + 0.003

def top_backtest(f, sign, n=20, step=5):
    """每 step 日調倉; 持有期報酬用 adj VWAP; 回傳 每日序列(依調倉期) 淨超額報酬"""
    s = (f * sign).where(elig)
    lbl = (AV.shift(-1 - step) / buy - 1)          # 持有 step 日
    rows = []
    prev = None
    for i in range(0, len(dates) - step - 1, step):
        d = dates[i]
        sc = s.iloc[i].dropna()
        if len(sc) < 60:
            prev = None; continue
        pick = sc.nlargest(n).index
        r = lbl.iloc[i]
        univ = r[sc.index].mean()
        port = r[pick].mean()
        if prev is None:
            to = 1.0
        else:
            to = 1 - len(set(pick) & set(prev)) / n     # 單邊換手比例
        cost = to * COST if prev is not None else 0.001425
        rows.append((d, port - univ, port - univ - cost, to))
        prev = pick
    return pd.DataFrame(rows, columns=["date", "gross", "net", "to"]).set_index("date")

def ann(x, a, b, step=5):
    x = x.loc[a:b]
    return x.mean() * 252 / step if len(x) > 10 else np.nan

res = []
names = list(F)
for k, nm in enumerate(names):
    f = F[nm].astype(float).where(elig)
    row = {"factor": nm}
    ics = {h: rank_ic(f, LBL[h]) for h in H_LIST}
    for h in H_LIST:
        for p, (a, b) in list(PER.items()) + [("SEL", SEL)]:
            m, ir, t = stats(ics[h], h, a, b)
            row[f"IC{h}_{p}"] = m; row[f"IR{h}_{p}"] = ir
            if h == 5: row[f"t5_{p}"] = t
    # 截面覆蓋率 & 自相關
    row["coverage"] = float((f.notna() & elig).sum().sum() / elig.sum().sum())
    fr = rank_rows(f)
    row["AC5"] = float(row_corr(fr, fr.shift(5)).loc[SEL[0]:].mean())
    sgn = 1.0 if row["IC5_SEL"] >= 0 else -1.0
    row["sign"] = sgn
    bt = top_backtest(f, sgn)
    for p, (a, b) in list(PER.items()) + [("SEL", SEL)]:
        row[f"XS_net_{p}"] = ann(bt["net"], a, b)
        row[f"XS_gross_{p}"] = ann(bt["gross"], a, b)
    row["turnover_wk"] = float(bt["to"].loc[SEL[0]:SEL[1]].mean())
    res.append(row)
    if k % 20 == 0:
        print(k, nm, round(row["IC5_SEL"], 4), round(row["IR5_SEL"], 3), flush=True)

R = pd.DataFrame(res).merge(meta, on="factor")
R.to_csv("factor_eval_all.csv", index=False, encoding="utf-8-sig")
print(R.shape)

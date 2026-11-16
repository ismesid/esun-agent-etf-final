"""
[第四輪用, 只適用 150 檔面板; 補齊 110 檔後 (第五輪) 由 common.eligible + 08_pillars.py 取代, 不需要再跑]
Step 7: 時點正確股票池 (point-in-time universe) 檢查

pit_universe.csv: 每年 7 月底 (2018~2026) 全市場重建的 上市市值前100 + 上櫃前50
  Y 年 8 月 ~ Y+1 年 7 月 的股票池 = Y 年 7 月底的名單 (2018 年 1~7 月沿用 2018 名單)

半套修正 (現在就能做): 只在目前有資料的 150 檔裡, 保留「當年就在前 150 大」的股票
  → 排除「後來才擠進名單的贏家」; 但「後來掉出名單的輸家」要等補資料 (extra_codes) 才能加回來
全套修正: 補齊 extra_codes 的股價/法人/營收後, panel 涵蓋所有歷年成員, 同一支程式自動變成全套
"""
import numpy as np, pandas as pd
from common import load_factors

P = pd.read_pickle("panel.pkl"); F = load_factors()
pit = pd.read_csv("pit_universe.csv", dtype={"code": str})
dates, cols = P["close"].index, P["close"].columns
mem = pd.DataFrame(False, index=dates, columns=cols)
for y, g in pit.groupby("year"):
    start = pd.Timestamp(f"{y}-08-01") if y > 2018 else dates[0]
    end = pd.Timestamp(f"{y + 1}-07-31")
    c = [x for x in g.code if x in cols]
    mem.loc[(dates >= start) & (dates <= end), c] = True

AV = P["avwap"]; halt = P["halt"].fillna(1) > 0
age = P["listed"].cumsum()
base = (age >= 120) & (~halt) & (~halt.shift(-1, fill_value=True))
UNIV = {"固定2026名單": base, "時點正確(半套)": base & mem}
print("平均每日股票數:", {k: round(float(v.sum(1).loc['2018-07-01':].mean()), 1) for k, v in UNIV.items()})

R = pd.read_csv("factor_eval_all.csv").set_index("factor")
BUY, SELL = 0.001425, 0.001425 + 0.003
TR = ["MOM_6_1", "MOM_12_1", "CNTD60", "SUMP60", "RSQR60"]; FX = ["F_HOLD_CHG60", "F_NETVOL20"]
RV = ["REV_ACCEL3", "REV_YOY_Z", "REV_YOY"]; BIAS = ["SIZE", "STD30", "MIN60"]
PER = {"2018-24 挑選期": ("2018-07-01", "2024-12-31"), "2025-26 考試期": ("2025-01-01", "2026-12-31")}

def rank_ic(f, lbl):
    m = f.notna() & lbl.notna()
    a = f.where(m).rank(axis=1); b = lbl.where(m).rank(axis=1)
    a = a.sub(a.mean(1), axis=0); b = b.sub(b.mean(1), axis=0)
    ic = (a * b).sum(1) / np.sqrt((a * a).sum(1) * (b * b).sum(1))
    return ic.where(m.sum(1) >= 30)

def composite(names, elig):
    s = None
    for n in names:
        r = (F[n].astype(float) * R.loc[n, "sign"]).where(elig).rank(axis=1, pct=True)
        s = r if s is None else s.add(r, fill_value=0)
    cnt = sum(F[n].where(elig).notna().astype(int) for n in names)
    return (s / cnt).where(cnt >= len(names) * 0.7)

def pillars(groups, elig):
    s = None
    for g in groups:
        c = composite(g, elig).rank(axis=1, pct=True) / len(groups)
        s = c if s is None else s.add(c)
    return s

def backtest(score, n=20, step=5, buf=40):
    hold = AV.shift(-1 - step) / AV.shift(-1) - 1
    out, prev = [], set()
    for i in range(0, len(dates) - step - 1, step):
        sc = score.iloc[i].dropna()
        if len(sc) < 40: prev = set(); continue
        order = sc.sort_values(ascending=False).index
        keep = [s for s in order[:buf] if s in prev]
        new = [s for s in order if s not in keep][: n - len(keep)]
        pick = set(keep) | set(new); r = hold.iloc[i]
        port, univ = r[list(pick)].mean(), r[sc.index].mean()
        cost = (len(prev - pick) * SELL + len(pick - prev) * BUY) / n if prev else BUY
        out.append((dates[i], port - cost, univ)); prev = pick
    return pd.DataFrame(out, columns=["date", "net", "univ"]).set_index("date")

def summ(bt, a, b, k=252 / 5):
    x = bt.loc[a:b]; ex = x.net - x.univ
    return {"股票池年化": (1 + x.univ).prod() ** (k / len(x)) - 1, "超額年化": ex.mean() * k, "IR": ex.mean() / ex.std() * np.sqrt(k)}

lbl20 = AV.shift(-21) / AV.shift(-1) - 1
rows = []
for uname, el in UNIV.items():
    for f in TR + FX + RV + BIAS:
        ic = rank_ic(F[f].astype(float).where(el), lbl20.where(el))
        for p, (a, b) in PER.items():
            x = ic.loc[a:b].dropna()
            rows.append(dict(universe=uname, item=f, period=p, IC20=x.mean(), IR20=x.mean() / x.std()))
IC = pd.DataFrame(rows)
rows = []
sets = {"趨勢+營收 兩支柱": lambda el: pillars([TR, RV], el), "三支柱": lambda el: pillars([TR, FX, RV], el),
        "營收3": lambda el: composite(RV, el), "趨勢5": lambda el: composite(TR, el), "偏誤因子3": lambda el: composite(BIAS, el)}
for uname, el in UNIV.items():
    for sname, fn in sets.items():
        bt = backtest(fn(el))
        for p, (a, b) in PER.items():
            rows.append(dict(universe=uname, set=sname, period=p, **summ(bt, a, b)))
CB = pd.DataFrame(rows)
IC.to_csv("pit_factor_ic.csv", index=False, encoding="utf-8-sig")
CB.to_csv("pit_composite.csv", index=False, encoding="utf-8-sig")
pd.set_option("display.width", 220)
print(IC.pivot_table(index="item", columns=["period", "universe"], values="IR20").round(3).to_string())
print(CB.pivot_table(index="set", columns=["period", "universe"], values=["超額年化", "IR"]).round(3).to_string())
print(CB.pivot_table(index="period", columns="universe", values="股票池年化", aggfunc="first").round(3))

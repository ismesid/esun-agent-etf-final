"""
Step 8: 支柱組合比較 (時點正確股票池, 全套修正)
  每個支柱 = 支柱內因子截面排名平均 → 再排名; 組合 = 支柱等權
  Top-20, 每 5 日調倉, 前 40 名緩衝, 扣成本
  只用 2018-24 挑選; 2025-26 只看不選
  營收支柱用三個因子: 試過 REV_3_12 / ACCEL3+YOY_Z / 三個, 三個在挑選期最好 (四支柱 IR 1.46)
  另外報: 股票池市值加權報酬 (近似大盤), 以及組合每年報酬
"""
import numpy as np, pandas as pd
from common import load_factors, eligible

P = pd.read_pickle("panel.pkl"); F = load_factors()
R = pd.read_csv("factor_eval_all.csv").set_index("factor")
AV = P["avwap"]; dates = AV.index
elig = eligible(P)
MC = P["mcap_m"]
BUY, SELL = 0.001425, 0.001425 + 0.003

PIL = {
    "趨勢": ["CNTD60", "MOM_12_1", "MOM_6_1", "SUMP60", "RSQR60"],
    "營收": ["REV_3_12", "REV_ACCEL3", "REV_YOY_Z"],
    "價值": ["DY", "EP", "SP", "BP"],
    "外資持股": ["F_HOLD"],
}
SETS = {
    "趨勢": ["趨勢"], "營收": ["營收"], "價值": ["價值"], "外資持股": ["外資持股"],
    "趨勢+營收": ["趨勢", "營收"],
    "趨勢+營收+外資持股": ["趨勢", "營收", "外資持股"],
    "趨勢+營收+價值": ["趨勢", "營收", "價值"],
    "四支柱": ["趨勢", "營收", "價值", "外資持股"],
}
PER = {"2018-24 挑選期": ("2018-07-01", "2024-12-31"), "2025-26 考試期": ("2025-01-01", "2026-12-31"),
       "P1 2018-22": ("2018-07-01", "2022-12-31"), "P2 2023-24": ("2023-01-01", "2024-12-31")}


from common import pillar_scores, combined_score, PILLARS
assert PIL == PILLARS, "08 與 common.PILLARS 不一致"
PS = pillar_scores(F, R, elig, PIL)


def score(pils):
    return combined_score(PS, elig, pils)


def backtest(sc, n=20, step=5, buf=40):
    hold = AV.shift(-1 - step) / AV.shift(-1) - 1
    out, prev = [], set()
    for i in range(0, len(dates) - step - 1, step):
        s = sc.iloc[i].dropna()
        if len(s) < 60: prev = set(); continue
        order = s.sort_values(ascending=False).index
        keep = [x for x in order[:buf] if x in prev]
        new = [x for x in order if x not in keep][: n - len(keep)]
        pick = set(keep) | set(new); r = hold.iloc[i]
        port = r[list(pick)].mean(); univ = r[s.index].mean()
        w = MC.iloc[i][s.index]; ok = r[s.index].notna()
        capw = float((r[s.index][ok] * w[ok]).sum() / w[ok].sum())
        cost = (len(prev - pick) * SELL + len(pick - prev) * BUY) / n if prev else BUY
        out.append((dates[i], port - cost, univ, capw, len(prev - pick) / n if prev else 1.0))
        prev = pick
    return pd.DataFrame(out, columns=["date", "net", "univ", "capw", "to"]).set_index("date")


def summ(bt, a, b, k=252 / 5):
    x = bt.loc[a:b]; ex = x.net - x.univ
    g = lambda s: (1 + s).prod() ** (k / len(s)) - 1
    nav = (1 + x.net).cumprod()
    return {"組合年化": g(x.net), "等權股票池年化": g(x.univ), "市值加權年化": g(x.capw), "超額年化": ex.mean() * k,
            "IR": ex.mean() / ex.std() * np.sqrt(k), "最大回撤": float((nav / nav.cummax() - 1).min()), "每週換手": x.to.mean()}


rows, yearly = [], []
for name, pils in SETS.items():
    bt = backtest(score(pils))
    for p, (a, b) in PER.items():
        rows.append(dict(組合=name, 期間=p, **summ(bt, a, b)))
    y = bt.groupby(bt.index.year).apply(lambda x: pd.Series({"組合": (1 + x.net).prod() - 1, "等權": (1 + x.univ).prod() - 1, "市值加權": (1 + x.capw).prod() - 1}))
    yearly.append(y.assign(set=name))
T = pd.DataFrame(rows); Y = pd.concat(yearly)
T.to_csv("pillar_compare.csv", index=False, encoding="utf-8-sig")
Y.to_csv("pillar_yearly.csv", encoding="utf-8-sig")
# 支柱間相關
samp = dates[(dates >= "2018-07-01") & (dates <= "2024-12-31")][::5]
C = pd.DataFrame({a: {b: float(PS[a].loc[samp].corrwith(PS[b].loc[samp], axis=1).mean()) for b in PS} for a in PS})
C.to_csv("pillar_corr.csv", encoding="utf-8-sig")
pd.set_option("display.width", 250)
print(T[T.期間.isin(["2018-24 挑選期", "2025-26 考試期"])].pivot_table(index="組合", columns="期間", values=["超額年化", "IR", "組合年化"]).round(3).to_string())
print(T[T.期間.isin(["P1 2018-22", "P2 2023-24"])].pivot_table(index="組合", columns="期間", values=["超額年化", "IR"]).round(3).to_string())
print(T.groupby("期間")[["等權股票池年化", "市值加權年化"]].first().round(3))
print(C.round(2))
print(Y[Y.set.isin(["趨勢+營收", "趨勢+營收+外資持股", "四支柱"])].round(3).to_string())

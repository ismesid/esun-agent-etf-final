"""
Step 10: 漏斗用的逐日統計 (之後每一折只對這些逐日序列取子集, 不必重算)

輸出 funnel_cache.pkl:
  IC[(universe, h)]   逐日 rank IC (dates × factors); universe ∈ official / pit / theme; 主池 = funnel_config.UNIVERSE
  AC5                  因子截面排名的 5 日自相關 (funnel_config.UNIVERSE)
  Q                    五分組平均 5 日報酬 (dates × factors × 5; 1 = 因子最小組) (funnel_config.UNIVERSE)
  CORR_DATES, CORR     每 5 個交易日一次的因子間截面 rank 相關矩陣 (funnel_config.UNIVERSE)
標籤: d+1 成交均價買、d+1+h 成交均價賣 (調整價), 只用 d+1 與 d+1+h 都有成交的股票
"""
import time, numpy as np, pandas as pd
from common import load_factors, eligible
from funnel_config import HORIZONS, H_MAIN, UNIVERSE

t0 = time.time()
P = pd.read_pickle("panel.pkl"); F = load_factors()
names = sorted(F)
AV = P["avwap"]; dates = AV.index; cols = AV.columns
LBL = {h: (AV.shift(-1 - h) / AV.shift(-1) - 1) for h in HORIZONS}
EL = {u: eligible(P, universe=u) for u in ["official", "pit", "theme"]}


def row_corr(a, b):
    a = a - np.nanmean(a, 1, keepdims=True); b = b - np.nanmean(b, 1, keepdims=True)
    num = np.nansum(a * b, 1); den = np.sqrt(np.nansum(a * a, 1) * np.nansum(b * b, 1))
    with np.errstate(invalid="ignore", divide="ignore"):
        return num / den


def rank_ic_series(f, lab, el):
    m = el & f.notna() & lab.notna()
    n = m.sum(1)
    ra = f.where(m).rank(axis=1).to_numpy(); rb = lab.where(m).rank(axis=1).to_numpy()
    ic = row_corr(ra, rb)
    ic[n.to_numpy() < 30] = np.nan
    return ic


IC = {}
for u, el in EL.items():
    hs = HORIZONS if u == UNIVERSE else [5, 20]
    for h in hs:
        IC[(u, h)] = pd.DataFrame({n: rank_ic_series(F[n].astype(float), LBL[h], el) for n in names}, index=dates)
    print(u, "IC done", round(time.time() - t0), "s", flush=True)

el = EL[UNIVERSE]
AC5, QS = {}, np.full((len(dates), len(names), 5), np.nan, dtype="float32")
RK = {}
lab5 = LBL[H_MAIN].where(el)
for j, n in enumerate(names):
    r = F[n].astype(float).where(el).rank(axis=1, pct=True)
    RK[n] = r
    AC5[n] = row_corr(r.to_numpy(), r.shift(5).to_numpy())
    g = np.ceil(r * 5).clip(1, 5)
    for q in range(1, 6):
        QS[:, j, q - 1] = lab5.where(g == q).mean(1).to_numpy()
AC5 = pd.DataFrame(AC5, index=dates)
print("AC5/Q done", round(time.time() - t0), "s", flush=True)

samp = np.arange(0, len(dates), 5)
CORR = np.full((len(samp), len(names), len(names)), np.nan, dtype="float32")
for k, i in enumerate(samp):
    M = np.vstack([RK[n].iloc[i].to_numpy() for n in names])        # factors × stocks (pct rank, NaN = 缺)
    ok = ~np.isnan(M)
    if ok.sum(1).min() < 30 and ok.any(1).sum() < 2: continue
    Mc = np.where(ok, M - np.nanmean(M, 1, keepdims=True), 0.0)
    cov = Mc @ Mc.T; nrm = np.sqrt(np.diag(cov))
    with np.errstate(invalid="ignore", divide="ignore"):
        C = cov / np.outer(nrm, nrm)
    C[ok.sum(1) < 30, :] = np.nan; C[:, ok.sum(1) < 30] = np.nan
    CORR[k] = C
print("CORR done", round(time.time() - t0), "s", flush=True)

pd.to_pickle({"names": names, "dates": dates, "IC": IC, "AC5": AC5, "Q": QS,
              "CORR_DATES": dates[samp], "CORR": CORR}, "funnel_cache.pkl")
print("saved", round(time.time() - t0), "s")

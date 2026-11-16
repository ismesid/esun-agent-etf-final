"""
Phase 5.4 因子報告與曝險分解 (預註冊 §6)。
因子: DY, F_HOLD, REV_YOY_Z, CNTD60, EP, MOM_12_1
 - 折內入選率/方向 (outputs/p3/fold_factor_table.csv; 正式折 2020–2024)
 - 逐年 IC5 (審計副本 funnel_cache: pit 池, h=5), 2018 只取 08-01 起; 2025–26 標已查看
 - 市值前 50 子池 IC5 (開發期 2018-08..2024)、與 SIZE (log 市值) 截面 rank 相關 (開發期平均)
 - 共同樣本 IC5 (六個因子皆有值的格)
 - 市場狀態: 依年度受限市值加權報酬正/負分組的平均 IC5 (不用於選期間)
曝險: 主要窗季節中, F4 與 E0 的平均持股 (每季末) 的 log 市值 z、60 日 beta、現況產業 (非 PIT) 權重
輸出 outputs/p5/factor_report.csv, outputs/p5/exposure.csv
"""
import os, sys, numpy as np, pandas as pd
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.engine.data import V3R, load_market
from src.engine.run import simulate
from src.engine.decide import EngineConfig
OUT = os.path.join(RV, "outputs", "p5")
FAC = ["DY", "F_HOLD", "REV_YOY_Z", "CNTD60", "EP", "MOM_12_1"]
cwd = os.getcwd(); os.chdir(V3R); sys.path.insert(0, V3R)
from common import load_factors, eligible, inp
K = pd.read_pickle("funnel_cache.pkl"); P = pd.read_pickle(inp("panel.pkl")); F = load_factors(); IND = pd.read_csv("industry.csv", dtype=str)
os.chdir(cwd)
IC = K["IC"][("pit", 5)]
FT = pd.read_csv(os.path.join(RV, "outputs", "p3", "fold_factor_table.csv")); FT = FT[FT.fold.isin([str(y) for y in range(2020, 2025)])]
el = eligible(P, universe="pit"); AV = P["avwap"]; lab = (AV.shift(-6) / AV.shift(-1) - 1).where(el)
mc = P["mcap_m"].where(el); top50 = mc.rank(axis=1, ascending=False) <= 50
dev = (P["close"].index >= "2018-08-01") & (P["close"].index <= "2024-12-31")
def ic(f, mask):
    f = f.where(mask & lab.notna()); l = lab.where(f.notna()); r = f.rank(axis=1).corrwith(l.rank(axis=1), axis=1); return r.where(f.notna().sum(1) >= 30)
common = el.copy()
for n in FAC: common &= F[n].notna()
cw_year = {}
md, _ = load_market("pit", "cash")
from src.engine.data import capw_benchmark
bm = capw_benchmark(md, "2018-08-01", "2026-10-14"); yr = bm.groupby(bm.index.year).capw.apply(lambda r: (1 + r).prod() - 1)
rows = []
for n in FAC:
    f = F[n].astype(float); s = FT[FT.factor == n]
    yic = IC[n].groupby(IC.index.year).mean(); yic.loc[2018] = IC[n]["2018-08-01":"2018-12-31"].mean()
    t50 = ic(f, el & top50); cm = ic(f, common)
    sz = f.where(el).rank(axis=1).corrwith(np.log(mc).rank(axis=1), axis=1)
    up = [y for y in range(2018, 2025) if yr.get(y, 0) > 0]; dn = [y for y in range(2018, 2025) if yr.get(y, 0) <= 0]
    rows.append(dict(factor=n, wf_selected_in_final_of_5=int(s.in_final.sum()), wf_gate4_of_5=int(s.gate4_kept.sum()),
                     wf_sign=";".join(sorted(set(s.sign.astype(int).astype(str)))) if len(s) else "",
                     IC5_dev=float(IC[n]["2018-08-01":"2024-12-31"].mean()), IC5_2025_26_viewed=float(IC[n]["2025-01-01":].mean()),
                     IC5_top50_dev=float(t50[dev].mean()), IC5_common_dev=float(cm[dev].mean()), corr_with_size_dev=float(sz[dev].mean()),
                     IC5_up_years=float(np.mean([yic.get(y, np.nan) for y in up])), IC5_down_years=float(np.mean([yic.get(y, np.nan) for y in dn])),
                     **{f"IC5_{y}": float(yic.get(y, np.nan)) for y in range(2018, 2027)}))
R = pd.DataFrame(rows); R.to_csv(os.path.join(OUT, "factor_report.csv"), index=False, encoding="utf-8-sig")
print("capw yearly:", yr.round(3).to_dict()); print(R.round(4).T.to_string())
# 曝險
W = pd.read_pickle(os.path.join(RV, "outputs", "p3", "wf_scores.pkl"))["scores"]
ra = P["ret_adj"].fillna(0); mret = pd.Series([float(np.nanmean(ra.iloc[i][md.eligible[i]])) for i in range(len(ra))], index=ra.index)

cov = ra.sub(ra.rolling(60).mean()).mul(mret - mret.rolling(60).mean(), axis=0).rolling(60).mean()
beta = cov.div(mret.rolling(60).var(), axis=0)
ind = dict(zip(IND.code, IND.group))          # 現況 GICS 產業群組 (非 PIT)
td = md.dates[md.dates >= "2019-12-31"]; ex = []
for nm, S, lam in [("E0", np.where(md.eligible, 0.0, np.nan), 0.0), ("F4", W["F4"], 1.0), ("S4", W["S4"], 1.0), ("V3_WF", W["V3_WF"], 1.0)]:
    for s in range(0, len(td), 25):
        if s + 24 >= len(td) or td[s + 24] > pd.Timestamp("2024-12-31"): break
        o, _, _ = simulate(md, S, td[s], td[s + 24], EngineConfig(n=22, lam=lam), keep_weights=True)
        w = o.iloc[-1]["weights"]; d = o.index[-1]
        lz = np.log(mc.loc[d]); z = (lz - lz.mean()) / lz.std()
        e = dict(strategy=nm, date=d.date(), size_z=sum(w[c] * z.get(c, np.nan) for c in w if np.isfinite(z.get(c, np.nan))),
                 beta60=sum(w[c] * beta.at[d, c] for c in w if np.isfinite(beta.at[d, c])), w2330=w.get("2330", 0.0))
        for c, x in w.items(): e[f"ind_{ind.get(c, 'NA')}"] = e.get(f"ind_{ind.get(c, 'NA')}", 0) + x
        ex.append(e)
X = pd.DataFrame(ex).fillna(0); X.to_csv(os.path.join(OUT, "exposure.csv"), index=False, encoding="utf-8-sig")
g = X.drop(columns=["date"]).groupby("strategy").mean().T
print(g.round(3).to_string())
g.to_csv(os.path.join(OUT, "exposure_summary.csv"), encoding="utf-8-sig")

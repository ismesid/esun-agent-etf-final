"""E1 四因子攻守角色（PLAN_v2 §2＋修訂一，探索，只用 ≤2024：決策日 2018-08-01～、標籤結束日 ≤ 2024-12-31）。
輸出 data/derived/final_report/e1/*.csv。用法：python analysis/final_report/e1_factor_roles.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lib"))
import bridge as B, common as C

B.set_stage("dev")
OUT = os.path.join(B.OUT, "e1"); os.makedirs(OUT, exist_ok=True)
md, P = B.load_market("pit")
P = {k: v for k, v in P.items()}
m = C.e0_continuous(md)
pool = C.universe(md)
L = C.labels(P, m, pool)
dev = (L["label_end"] <= pd.Timestamp(B.DEV[1])) & (pd.Series(md.dates, index=md.dates) >= pd.Timestamp(B.DEV[0]))
PRED = ["DY", "F_HOLD", "CNTD60", "REV_YOY_Z", "F_NETVOL20", "VOL20", "STD60", "IVOL60", "SIZE"]
F = C.pred_frames(md, PRED)
F.update({k: v.where(pool) for k, v in C.own_risk(P, m).items() if k != "n_down"})
FACT = PRED + ["VOL60", "BETA120", "DBETA120", "MDD60"]   # IVOL60、BETA_MKT60 類為非 PIT 母體，只作探索參考
LAB = ["YR", "YS", "YU", "MAE"]

def ic_rows(Fd, tag):
    rows = []
    for f in FACT:
        for y in LAB:
            ic = C.cs_spearman(Fd[f], L[y])[dev]
            yr = ic.groupby(ic.index.year).mean()
            rows.append(dict(version=tag, factor=f, label=y, ic=ic.mean(), t23=C.nw_t(ic, 23), t48=C.nw_t(ic, 48), days=ic.notna().sum(),
                             **{f"y{k}": v for k, v in yr.items()}))
    return rows

rows = ic_rows(F, "raw")
logmc = np.log(C.frame(md, md.mcap).where(pool))
R = {f: C.resid_cs(F[f], [logmc, F["BETA120"]]) for f in FACT if f not in ("SIZE", "BETA120")}
R["SIZE"] = F["SIZE"]; R["BETA120"] = F["BETA120"]
rows += [r for r in ic_rows(R, "resid_size_beta") if r["label"] in ("YR", "YS")]
T = pd.DataFrame(rows); T.to_csv(os.path.join(OUT, "ic_table.csv"), index=False, encoding="utf-8-sig")
print(T[T.version == "raw"].pivot(index="factor", columns="label", values="ic").round(4).to_string())
print(T[T.version == "raw"].pivot(index="factor", columns="label", values="t23").round(2).to_string())

# F_HOLD × 外資近期買賣 2×2（每日 F_HOLD 以池內中位數分高低；F_NETVOL20 以 0 分）
hi = F["F_HOLD"].gt(F["F_HOLD"].median(axis=1), axis=0); sell = F["F_NETVOL20"] < 0
ok = F["F_HOLD"].notna() & F["F_NETVOL20"].notna() & pool
terc = logmc.rank(axis=1, pct=True).apply(lambda s: pd.cut(s, [0, 1 / 3, 2 / 3, 1], labels=["小", "中", "大"]), axis=1)
g = []
for y in ("YR", "YS", "MAE"):
    for h in (True, False):
        for s in (True, False):
            msk = ok & (hi == h) & (sell == s)
            v = L[y].where(msk)[dev]
            # 先日內平均再跨日平均（每天權重相同）
            g.append(dict(label=y, F_HOLD="高" if h else "低", foreign="賣超" if s else "買超", size="全部", mean=v.mean(axis=1).mean(), n_days=v.notna().any(axis=1).sum()))
            for t in ("小", "中", "大"):
                v2 = L[y].where(msk & (terc == t))[dev]
                g.append(dict(label=y, F_HOLD="高" if h else "低", foreign="賣超" if s else "買超", size=t, mean=v2.mean(axis=1).mean(), n_days=v2.notna().any(axis=1).sum()))
pd.DataFrame(g).to_csv(os.path.join(OUT, "fhold_2x2.csv"), index=False, encoding="utf-8-sig")

# F_HOLD 條件 IC：事前（F_d > 開發期第 70 百分位）vs 其他；事後（未來 24 日 F 平均 > 同門檻）
Fd = C.foreign_breadth(F["F_NETVOL20"], pool)
thr = Fd[dev].quantile(0.7)
fut = Fd.rolling(C.H).mean().shift(-C.H)
cond = []
for y in ("YR", "YS"):
    ic = C.cs_spearman(F["F_HOLD"], L[y])[dev]
    for kind, reg in (("事前", Fd[dev] > thr), ("事後", fut[dev] > thr)):
        a, b = ic[reg], ic[~reg]
        rng = np.random.default_rng(20261215); diffs = []
        idx = np.arange(len(ic)); vals = ic.to_numpy(); r_ = reg.to_numpy()
        for _ in range(2000):                                    # 區塊 bootstrap（L=24）
            st = rng.integers(0, len(idx) - 24, int(np.ceil(len(idx) / 24))); s = (st[:, None] + np.arange(24)).ravel()[:len(idx)]
            v, rr = vals[s], r_[s]; diffs.append(np.nanmean(v[rr]) - np.nanmean(v[~rr]))
        cond.append(dict(label=y, kind=kind, threshold=thr, ic_stress=a.mean(), days_stress=a.notna().sum(), ic_other=b.mean(), days_other=b.notna().sum(),
                         dIC=a.mean() - b.mean(), ci90_lo=np.nanquantile(diffs, .05), ci90_hi=np.nanquantile(diffs, .95)))
pd.DataFrame(cond).to_csv(os.path.join(OUT, "fhold_conditional_ic.csv"), index=False, encoding="utf-8-sig")
print(pd.DataFrame(cond).round(4).to_string())

# F_HOLD 延後一天
lag = [dict(label=y, ic_lag0=C.cs_spearman(F["F_HOLD"], L[y])[dev].mean(), ic_lag1=C.cs_spearman(F["F_HOLD"].shift(1), L[y])[dev].mean()) for y in ("YR", "YS")]
pd.DataFrame(lag).to_csv(os.path.join(OUT, "fhold_lag1.csv"), index=False, encoding="utf-8-sig")

# P5 移除單一因子的季貢獻，依 E0 漲跌（描述；P5 既有 2020–24 結果）
S5 = pd.read_csv(os.path.join(B.REM_OUT, "p5", "seasons.csv"))
S5 = S5[S5.window == "main_2020_2024"].pivot(index="decision", columns="strategy", values="ret")
ab = []
for f in ("DY", "F_HOLD", "CNTD60", "REV_YOY_Z"):
    c = S5["F4"] - S5[f"F4_minus_{f}"]
    for side, msk in (("E0 上漲季", S5["E0"] > 0), ("E0 下跌季", S5["E0"] <= 0)):
        ab.append(dict(factor=f, side=side, seasons=int(msk.sum()), mean_contrib=c[msk].mean(), helped=int((c[msk] > 0).sum())))
pd.DataFrame(ab).to_csv(os.path.join(OUT, "p5_ablation_updown.csv"), index=False, encoding="utf-8-sig")
print(pd.DataFrame(ab).round(4).to_string())
print("down-day share of YS missing:", float(L["YS"][dev].isna().where(L["YR"][dev].notna()).mean().mean()))

"""E2 市場壓力代理指標（PLAN_v2 §3，次要研究）。
階段：python e2_market_stress.py dev   → 開發期逐年前推＋描述（標籤結束 ≤ 2024-12-31）
      python e2_market_stress.py val   → 2025 驗證（用 ≤2024 成熟標籤估）
      python e2_market_stress.py test  → 2026 評估（需 FREEZE；用 ≤2025 成熟標籤估）
輸出 data/derived/final_report/e2/
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lib"))
import bridge as B, common as C, margin as MG

STAGE = sys.argv[1] if len(sys.argv) > 1 else "dev"
B.set_stage(STAGE)
OUT = os.path.join(B.OUT, "e2"); os.makedirs(OUT, exist_ok=True)
md, P = B.load_market("pit")
m = C.e0_continuous(md)
pool = C.universe(md)
dates = pd.Series(md.dates, index=md.dates)
fnv = C.pred_frames(md, ["F_NETVOL20"])["F_NETVOL20"]

Bd = C.breadth(P, pool); Fd = C.foreign_breadth(fnv, pool)
S = (C.past_pct(Bd) + C.past_pct(Fd)) / 2
mm = m.reindex(md.dates)
V20 = mm.rolling(20, min_periods=20).std()
R20 = mm.rolling(20, min_periods=20).sum()
M, bad = MG.margin_change20(md.dates)
bad.to_csv(os.path.join(OUT, "margin_problems.csv"), index=False)
neg = np.maximum(-mm, 0); ab = mm.abs()
Lm = sum(neg.shift(-j) for j in range(1, C.H + 1))
Aden = sum(ab.shift(-j) for j in range(1, C.H + 1))
Aneg = (Lm / Aden).where(Aden > 0)
lab_end = dates.shift(-C.H)
D = pd.DataFrame(dict(S=S, B=Bd, F=Fd, QB=C.past_pct(Bd), QF=C.past_pct(Fd), V20=V20, R20=R20, M=M, L=Lm, A=Aneg, label_end=lab_end))
D = D[D.index >= pd.Timestamp(B.DEV[0])]
D.to_csv(os.path.join(OUT, f"daily_{STAGE}.csv"), encoding="utf-8-sig")

FAMILIES = {"main": {"M0": ["V20"], "M1": ["V20", "S"]},
            "ret": {"M0r": ["V20", "R20"], "M1r": ["V20", "R20", "S"]},
            "margin": {"M0": ["V20"], "M1": ["V20", "S"], "M2": ["V20", "S", "M"]}}


def fit_pred(train, test, xs, y="L"):
    tr = train.dropna(subset=xs + [y]); te = test.dropna(subset=xs + [y])
    A = np.column_stack([np.ones(len(tr))] + [tr[x] for x in xs])
    b, *_ = np.linalg.lstsq(A, tr[y].to_numpy(), rcond=None)
    At = np.column_stack([np.ones(len(te))] + [te[x] for x in xs])
    return pd.Series(At @ b, index=te.index), b


def oos(blocks, fam, y="L"):
    """同一家族的模型在共同有效日期上訓練與評估；逐年 SSE 先加總再算合併 R²。"""
    MODELS = FAMILIES[fam]
    need = sorted({x for v in MODELS.values() for x in v} | {y})
    preds, yearly = [], []
    for tr_m, te_m in blocks:
        tr = D[tr_m].dropna(subset=need); te = D[te_m].dropna(subset=need)
        if len(tr) < 50 or len(te) == 0:
            continue
        p = {}; coefs = {}
        for k, xs in MODELS.items():
            p[k], coefs[k] = fit_pred(tr, te, xs, y)
        Pk = pd.DataFrame(p).assign(y=te[y]); preds.append(Pk)
        ks = list(MODELS); base, alt = ks[0], ks[1]
        yearly.append(dict(family=fam, target=y, period=str(te.index[0].year), n_train=len(tr), n_test=len(te),
                           coef_S=coefs[alt][-1] if fam != "margin" else coefs["M1"][-1],
                           coef_M=coefs["M2"][-1] if fam == "margin" else np.nan,
                           sse_base=float(((Pk.y - Pk[base]) ** 2).sum()), sse_alt=float(((Pk.y - Pk[alt]) ** 2).sum()),
                           sse_M2=float(((Pk.y - Pk["M2"]) ** 2).sum()) if fam == "margin" else np.nan))
    if not preds:
        return None, dict(family=fam, target=y, n=0, R2inc=np.nan, note="資料不足（融資未齊）"), pd.DataFrame(yearly)
    Pr = pd.concat(preds); sse = {k: float(((Pr.y - Pr[k]) ** 2).sum()) for k in MODELS}
    ks = list(MODELS)
    r = dict(family=fam, target=y, n=len(Pr), R2inc=1 - sse[ks[1]] / sse[ks[0]])
    if fam == "margin":
        r["R2inc_M2_M1"] = 1 - sse["M2"] / sse["M1"]
    return Pr, r, pd.DataFrame(yearly)


def mature(before):
    return D.label_end < pd.Timestamp(before)


res, yr = [], []
for y in ("L", "A"):
    if STAGE == "dev":
        blocks = [(mature(f"{Y}-01-01"), (D.index.year == Y) & (D.label_end <= pd.Timestamp(B.DEV[1]))) for Y in range(2020, 2025)]
    elif STAGE == "val":
        blocks = [(mature("2025-01-01"), (D.index.year == 2025) & (D.label_end <= pd.Timestamp(B.VAL[1])))]
    else:
        blocks = [(mature("2026-01-01"), (D.index >= pd.Timestamp(B.TEST[0])) & (D.label_end <= pd.Timestamp(B.TEST[1])))]
    for fam in FAMILIES:
        Pr, r, Y_ = oos(blocks, fam, y)
        if Pr is not None: Pr.to_csv(os.path.join(OUT, f"oos_{STAGE}_{fam}_{y}.csv"), encoding="utf-8-sig")
        res.append(r); yr.append(Y_)
pd.DataFrame(res).to_csv(os.path.join(OUT, f"oos_summary_{STAGE}.csv"), index=False, encoding="utf-8-sig")
pd.concat(yr).to_csv(os.path.join(OUT, f"oos_yearly_{STAGE}.csv"), index=False, encoding="utf-8-sig")
print(pd.DataFrame(res).round(4).to_string()); print(pd.concat(yr).round(5).to_string())

# 描述（同一期間）
per = {"dev": (B.DEV[0], B.DEV[1]), "val": B.VAL, "test": B.TEST}[STAGE]
X = D[(D.index >= pd.Timestamp(per[0])) & (D.label_end <= pd.Timestamp(per[1]))]
desc = dict(stage=STAGE, days=len(X), spearman_S_L=X[["S", "L"]].corr("spearman").iloc[0, 1],
            spearman_S_A=X[["S", "A"]].corr("spearman").iloc[0, 1], spearman_V_L=X[["V20", "L"]].corr("spearman").iloc[0, 1],
            spearman_M_L=X[["M", "L"]].corr("spearman").iloc[0, 1], margin_missing=len(bad))
# HAC 迴歸 t（OLS L~V20+S，Newey–West lag 23/48）
Z = X.dropna(subset=["L", "V20", "S"])
A = np.column_stack([np.ones(len(Z)), Z.V20, Z.S]); b, *_ = np.linalg.lstsq(A, Z.L.to_numpy(), rcond=None); e = Z.L.to_numpy() - A @ b
for lag in (23, 48):
    n = len(e); XtX = np.linalg.inv(A.T @ A); Sg = (A * e[:, None]).T @ (A * e[:, None])
    for k in range(1, lag + 1):
        G = (A[k:] * e[k:, None]).T @ (A[:-k] * e[:-k, None]); Sg += (1 - k / (lag + 1)) * (G + G.T)
    se = np.sqrt(np.diag(XtX @ Sg @ XtX)); desc[f"gamma_S"] = b[2]; desc[f"t_S_lag{lag}"] = b[2] / se[2]

# 「平靜但脆弱」2×2 與外資 × 融資 2×2（切點：開發期中位數）
Dd = D[(D.index >= pd.Timestamp(B.DEV[0])) & (D.label_end <= pd.Timestamp(B.DEV[1]))]
v_med, s_med, f_med = Dd.V20.median(), Dd.S.median(), Dd.QF.median()
X = X.assign(vol=np.where(X.V20 > v_med, "高波動", "低波動"), stress=np.where(X.S > s_med, "高壓力", "低壓力"),
             fpress=np.where(X.F > Dd.F.quantile(0.7), "外資賣壓高", "外資賣壓低"), marg=np.where(X.M > 0, "融資增加", np.where(X.M <= 0, "融資非增加", "缺")))
g1 = X.groupby(["vol", "stress"]).agg(days=("L", "size"), L=("L", "mean"), A=("A", "mean"))
g2 = X[X.marg != "缺"].groupby(["fpress", "marg"]).agg(days=("L", "size"), L=("L", "mean"), A=("A", "mean"))
g1.to_csv(os.path.join(OUT, f"calm_fragile_{STAGE}.csv"), encoding="utf-8-sig")
g2.to_csv(os.path.join(OUT, f"foreign_margin_{STAGE}.csv"), encoding="utf-8-sig")
out = pd.DataFrame([{**desc, "S_thr80_dev": Dd.S.quantile(0.8), "F_thr70_dev": Dd.F.quantile(0.7), "V20_med_dev": v_med, "S_med_dev": s_med}])
out.to_csv(os.path.join(OUT, f"summary_{STAGE}.csv"), index=False, encoding="utf-8-sig")
print(out.T.to_string()); print(g1.round(4).to_string()); print(g2.round(4).to_string())

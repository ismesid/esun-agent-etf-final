"""
P10 實驗 C (F4_EW; 計畫 v2 §2): F4 四因子, 權重 = 近期 IC20 指數加權平均 (負值→0), 每季更新日 k 用 t ≤ k−21 的列。
使用 exec 載入的 V3 原程式 (score_from、IC 快取、RK、EL_SEL、train_mask、run_gates)。
所有函式接收 ic20 (DataFrame, 日期 × 4 因子) 與可覆寫的 RK, 讓 S3 的擾動檢驗能重跑同一流程。
"""
from __future__ import annotations
import os
import numpy as np, pandas as pd
from scipy.stats import rankdata
from . import p10_common as PC
from .p9_funnel import FOLDS

START = pd.Timestamp("2018-08-01")


class CEnv:
    def __init__(self):
        from . import p9_funnel
        self.G = p9_funnel.load(pool=None)
        G = self.G; self.dates = G["dates"]; self.codes = list(G["codes"]); self.T = len(self.dates)
        self.md = G["md"]
        self.U = np.array(sorted({self.idx(a) for a, b in PC.seasons(self.dates, "2019-12-31", "2024-12-31") +
                                   PC.seasons(self.dates, "2024-12-31", "2026-10-14")}))
        self.ic20 = G["IC"][("pit", 20)][PC.F4].copy()
        L = pd.read_parquet(os.path.join(PC.RV, "outputs", "p3", "handoff", "labels.parquet"))
        L = L[L.horizon == 20]; di = pd.Index(self.dates); ci = pd.Index(self.codes)
        t = di.get_indexer(L.date); i = ci.get_indexer(L.code.astype(str)); ok = (t >= 0) & (i >= 0)
        self.y20 = np.full((self.T, len(self.codes)), np.nan); self.y20[t[ok], i[ok]] = L.label.to_numpy()[ok]
        self.start = int(np.searchsorted(self.dates.values, np.datetime64(START)))
        self._f4w = {}

    def idx(self, d):
        return int(np.searchsorted(self.dates.values, np.datetime64(pd.Timestamp(d))))

    def f4_weight(self, cutoff):
        """F4 原權重 = 該折訓練期 |IC5| (= run_gates(...)["weight"])"""
        if cutoff not in self._f4w:
            train, _ = self.G["train_mask"](cutoff)
            g = self.G["run_gates"](train)
            self._f4w[cutoff] = {f: float(g["weight"][f]) for f in PC.F4}
        return self._f4w[cutoff]


def ew_weights(ic20, k, hl, start, purge=PC.PURGE):
    """更新日 k: 用 start ≤ t ≤ k−purge 的 IC20 列; w_t = 0.5^((k−purge−t)/HL); 回傳 (權重 dict, 最後使用列, 是否退回)"""
    last = k - purge
    A = ic20.to_numpy()[start:last + 1]                                   # (n, 4)
    if A.shape[0] == 0:
        return {f: 0.0 for f in PC.F4}, last
    age = (last - np.arange(start, last + 1)).astype(float)
    w = np.ones_like(age) if hl is None else 0.5 ** (age / hl)
    out = {}
    for j, f in enumerate(PC.F4):
        m = ~np.isnan(A[:, j])
        e = float((w[m] * A[m, j]).sum() / w[m].sum()) if m.any() and w[m].sum() > 0 else np.nan
        out[f] = 0.0 if not np.isfinite(e) else max(e, 0.0)
    return out, last


def score_days(env, wts, days_mask, fallback_w):
    """score_from 用權重 > 0 的因子 (方向 +1); 四個都 0 → 退回 F4 原權重"""
    sel = [f for f in PC.F4 if wts[f] > 0]; fb = False
    if not sel:
        sel, wts, fb = list(PC.F4), fallback_w, True
    S = env.G["score_from"](sel, pd.Series({f: 1.0 for f in PC.F4}), wts, days_mask)
    return S, fb


def daily_ic20(env, S, days):
    out = []
    el = env.md.eligible
    for t in days:
        m = el[t] & ~np.isnan(S[t]) & ~np.isnan(env.y20[t])
        if m.sum() < 30: continue
        a, b = rankdata(S[t][m]), rankdata(env.y20[t][m]); a -= a.mean(); b -= b.mean()
        den = np.sqrt((a * a).sum() * (b * b).sum()); out.append(0.0 if den == 0 else float((a * b).sum() / den))
    return float(np.mean(out)) if out else 0.0


def select_hl(env, fold, ic20, purge=PC.PURGE):
    """§2.4: 驗證期每 25 日一個模擬更新日 v, 權重用訓練日中 t' ≤ v−21 的列 (t' 亦 ≤ 訓練日上限)"""
    nm, cutoff, a, b = fold[:4]
    train, ci = env.G["train_mask"](cutoff); tr = np.where(train)[0]
    V = max(60, int(round(0.25 * len(tr)))); val = tr[-V:]
    vs = val[::25]; fbw = env.f4_weight(cutoff); res = []; max_row = -1
    for hl in PC.HL_C:
        S = np.full((env.T, len(env.codes)), np.nan)
        for j, v in enumerate(vs):
            seg = val[(val >= v) & (val < (vs[j + 1] if j + 1 < len(vs) else val[-1] + 1))]
            ic_tr = ic20.copy(); ic_tr.iloc[tr[-1] + 1:] = np.nan                  # 只用訓練日的列
            wts, last = ew_weights(ic_tr, v, hl, env.start, purge); max_row = max(max_row, min(last, tr[-1]))
            mask = np.zeros(env.T, bool); mask[seg] = True
            Sk, _ = score_days(env, wts, mask, fbw); S[seg] = Sk[seg]
        res.append(dict(hl=hl, val_ic=daily_ic20(env, S, val)))
    order = sorted(res, key=lambda r: (-round(r["val_ic"], 12), -(r["hl"] if r["hl"] is not None else 10 ** 9)))
    return order[0]["hl"], res, dict(n_train=len(tr), V=V, val_first=str(env.dates[val[0]].date()), max_row_used=int(max_row),
                                      tr_last=int(tr[-1]))


def score_fold(env, fold, ic20, hl, purge=PC.PURGE):
    """測試窗每日 t 用 k(t) = max{u ∈ U: u ≤ t} 的權重; 回傳 S (只填測試窗)、每個 k 的權重紀錄"""
    nm, cutoff, a, b = fold[:4]
    test = np.where((env.dates >= pd.Timestamp(a)) & (env.dates <= pd.Timestamp(b)))[0]
    kt = np.array([env.U[env.U <= t].max() for t in test])
    S = np.full((env.T, len(env.codes)), np.nan); fbw = env.f4_weight(cutoff); recs = []
    for k in np.unique(kt):
        days = test[kt == k]; mask = np.zeros(env.T, bool); mask[days] = True
        wts, last = ew_weights(ic20, int(k), hl, env.start, purge)
        Sk, fb = score_days(env, wts, mask, fbw); S[days] = Sk[days]
        recs.append(dict(fold=nm, k=str(env.dates[k].date()), k_idx=int(k), last_row=int(last), fallback=fb,
                         **{f"w_{f}": wts[f] for f in PC.F4}, n_days=len(days)))
    return S, recs, test, kt


def run_fold(env, fold, ic20=None, purge=PC.PURGE, fixed_hl="select"):
    ic20 = env.ic20 if ic20 is None else ic20
    if fixed_hl == "select":
        hl, tun, info = select_hl(env, fold, ic20, purge)
    else:
        hl, tun, info = fixed_hl, [], {}
    S, recs, test, kt = score_fold(env, fold, ic20, hl, purge)
    return dict(S=S, hl=hl, tuning=tun, info=info, recs=recs, test=test, kt=kt)


def f4_repro(env, fold):
    """R7: 權重 = g["weight"], 方向 +1, 不截斷, 整折固定 → 須等於 wf_scores 的 F4"""
    nm, cutoff, a, b = fold[:4]
    test = (env.dates >= pd.Timestamp(a)) & (env.dates <= pd.Timestamp(b))
    return env.G["score_from"](list(PC.F4), pd.Series({f: 1.0 for f in PC.F4}), env.f4_weight(cutoff), test), test

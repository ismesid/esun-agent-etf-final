"""
P9 新模型 (計畫 §5): 資料準備、LightGBM / ElasticNet / Lasso 的折內訓練、選因子與打分。
所有函式只接收陣列 (日期 × 股票 × 因子), 讓 S3 的洩漏檢驗可以傳入擾動後的資料重跑同一流程。
"""
from __future__ import annotations
import glob, os, warnings
import numpy as np, pandas as pd
from . import p9_common as PC

H = os.path.join(PC.RV, "outputs", "p3", "handoff")
START = pd.Timestamp("2018-08-01")
PURGE = 21                 # = p3 train_mask 的 HMAX + 1
MIN_N = 30
K_SEL = 4
LGB_FIXED = dict(objective="regression", metric="None", min_data_in_leaf=500, feature_fraction=0.5, bagging_fraction=0.7,
                 bagging_freq=1, lambda_l2=10.0, max_bin=63, seed=20261021, deterministic=True, force_col_wise=True,
                 num_threads=8, verbosity=-1)
LGB_GRID = [(d, lr) for d in (1, 2, 3) for lr in (0.01, 0.1)]
EN_ALPHAS = [10 ** e for e in np.linspace(-5, -2, 13)]


# ------------------------------------------------------------------ 資料
def rank_map(A, mask):
    """逐日截面排名 → [-1,1] (平均名次; n<2 → 0); A: (T,N), mask: (T,N) 可選池; 不在池 → NaN"""
    df = pd.DataFrame(np.where(mask, A, np.nan))
    r = df.rank(axis=1, method="average"); n = df.notna().sum(axis=1).to_numpy()[:, None]
    with np.errstate(invalid="ignore", divide="ignore"):
        x = np.where(n >= 2, 2.0 * (r.to_numpy() - 1) / (n - 1) - 1.0, 0.0)
    return np.where(mask & ~np.isnan(A), x, np.where(mask, np.nan, np.nan))


def load_data(md, features):
    """回傳 dict: raw (T,N,F) 原始值、y5/y1 (T,N) 標籤、avail5 (T,N) 標籤可得時間 (ns)、el (T,N) 可選池 (引擎 md.eligible, 且當日 ≥ 30 檔)"""
    dates, codes = md.dates, list(md.codes)
    di = pd.Index(dates); ci = pd.Index(codes)
    T, N, Fn = len(dates), len(codes), len(features)
    raw = np.full((T, N, Fn), np.nan, dtype="float32")
    for p in sorted(glob.glob(os.path.join(H, "predictors_*.parquet"))):
        X = pd.read_parquet(p, columns=["date", "code"] + list(features))
        t = di.get_indexer(X.date); i = ci.get_indexer(X.code.astype(str)); ok = (t >= 0) & (i >= 0)
        raw[t[ok], i[ok], :] = X.loc[ok, features].to_numpy("float32")
    L = pd.read_parquet(os.path.join(H, "labels.parquet"))
    out = {}
    for h in (1, 5):
        Lh = L[L.horizon == h]; t = di.get_indexer(Lh.date); i = ci.get_indexer(Lh.code.astype(str)); ok = (t >= 0) & (i >= 0)
        y = np.full((T, N), np.nan); y[t[ok], i[ok]] = Lh.label.to_numpy()[ok]; out[f"y{h}"] = y
        if h == 5:
            av = np.full((T, N), np.iinfo("int64").max, dtype="int64")
            av[t[ok], i[ok]] = Lh.label_available_at.dt.tz_convert("Asia/Taipei").dt.tz_localize(None).to_numpy("datetime64[ns]").astype("int64")[ok]
            out["avail5"] = av
    el = md.eligible.copy()
    el[el.sum(axis=1) < MIN_N] = False
    return dict(raw=raw, el=el, dates=dates, codes=codes, features=list(features), **out)


def ranked_features(D):
    """(T,N,F) 排名到 [-1,1], 缺值 → 0, 不在可選池 → NaN (整列不用)"""
    raw, el = D["raw"], D["el"]
    X = np.empty_like(raw)
    for f in range(raw.shape[2]):
        X[:, :, f] = np.nan_to_num(rank_map(raw[:, :, f], el), nan=0.0)
    X[~el] = np.nan
    return X


def ranked_label(y, el):
    return rank_map(y, el & ~np.isnan(y))


# ------------------------------------------------------------------ 折
def fold_days(dates, cutoff):
    """訓練日 (同 p3 train_mask): d ≥ 2018-08-01 且 d ≤ cutoff 前第 21 個交易日"""
    ci = int(np.searchsorted(dates.values, np.datetime64(pd.Timestamp(cutoff)), side="right")) - 1
    idx = np.arange(len(dates))
    return np.where((dates >= START) & (idx <= ci - PURGE))[0]


def split_days(train_days):
    n = len(train_days); V = max(60, int(round(0.25 * n)))
    val = train_days[-V:]
    sub = train_days[train_days <= val[0] - PURGE]
    return sub, val


def rows(X, Y, days):
    """展開成樣本: 只取可選池且有標籤的列; 回傳 Xr, yr, day_id"""
    xs, ys, gs = [], [], []
    for t in days:
        m = ~np.isnan(X[t, :, 0]) & ~np.isnan(Y[t])
        if m.sum() < MIN_N: continue
        xs.append(X[t][m]); ys.append(Y[t][m]); gs.append(np.full(m.sum(), t))
    if not xs:
        return np.empty((0, X.shape[2]), "float32"), np.empty(0), np.empty(0, int)
    return np.vstack(xs), np.concatenate(ys), np.concatenate(gs)


def _avg_rank(v):
    """平均名次 (同 pandas rank(method='average'))"""
    from scipy.stats import rankdata
    return rankdata(v, method="average")


class DailyIC:
    """每日 Spearman IC 的平均 (每日 ≥ 30 檔; 預測常數 → 0)。y、g 固定時預先切段並算好標籤名次, 供 early stopping 反覆呼叫"""
    def __init__(self, y, g):
        g = np.asarray(g); o = np.argsort(g, kind="stable"); self.o = o
        gs = g[o]; cut = np.flatnonzero(np.diff(gs)) + 1
        self.seg = [s for s in np.split(np.arange(len(gs)), cut) if len(s) >= MIN_N]
        yo = np.asarray(y, float)[o]
        self.ry = [(_avg_rank(yo[s]) - _avg_rank(yo[s]).mean()) for s in self.seg]

    def __call__(self, pred):
        po = np.asarray(pred, float)[self.o]; out = []
        for s, ry in zip(self.seg, self.ry):
            rp = _avg_rank(po[s]); rp = rp - rp.mean()
            den = np.sqrt((rp * rp).sum() * (ry * ry).sum())
            out.append(0.0 if den == 0 else float((rp * ry).sum() / den))
        return float(np.mean(out)) if out else 0.0


def daily_ic(pred, y, g):
    return DailyIC(y, g)(pred)


# ------------------------------------------------------------------ 模型
def fit_lgb(Xs, ys, Xv, yv, gv):
    import lightgbm as lgb
    dic = DailyIC(yv, gv)
    feval = lambda p, data: ("ic", dic(p), True)
    res = []
    dtr = lgb.Dataset(Xs, ys, free_raw_data=False, params={"max_bin": 63})
    for depth, lr in LGB_GRID:
        prm = {**LGB_FIXED, "max_depth": depth, "num_leaves": 2 ** depth, "learning_rate": lr}
        dv = lgb.Dataset(Xv, yv, reference=dtr)
        bst = lgb.train(prm, dtr, num_boost_round=1000, valid_sets=[dv], feval=feval,
                        callbacks=[lgb.early_stopping(100, first_metric_only=True, verbose=False)])
        res.append(dict(depth=depth, lr=lr, best_iter=int(bst.best_iteration), val_ic=float(bst.best_score["valid_0"]["ic"]), model=bst))
    best = sorted(res, key=lambda r: (-round(r["val_ic"], 12), r["depth"], -r["lr"]))[0]
    return best, [{k: v for k, v in r.items() if k != "model"} for r in res]


def fit_en(Xs, ys, Xv, yv, gv, l1_ratio):
    from sklearn.linear_model import ElasticNet
    from sklearn.exceptions import ConvergenceWarning
    res, nwarn = [], 0; dic = DailyIC(yv, gv)
    for a in EN_ALPHAS:
        m = ElasticNet(alpha=a, l1_ratio=l1_ratio, fit_intercept=True, precompute=True, tol=1e-4, max_iter=10000,   # 偏離 D2
                       selection="cyclic")
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always", ConvergenceWarning)
            m.fit(Xs.astype('float64'), ys); nwarn += sum(issubclass(x.category, ConvergenceWarning) for x in w)
        res.append(dict(alpha=a, val_ic=dic(m.predict(Xv)), nnz=int((m.coef_ != 0).sum()), model=m))
    best = sorted(res, key=lambda r: (-round(r["val_ic"], 12), -r["alpha"]))[0]
    return best, [{k: v for k, v in r.items() if k != "model"} for r in res], nwarn


def predict_days(model, X, days, kind, best_iter=None):
    T, N, _ = X.shape; S = np.full((T, N), np.nan)
    for t in days:
        m = ~np.isnan(X[t, :, 0])
        if m.sum() < MIN_N: continue
        S[t, m] = model.predict(X[t][m], num_iteration=best_iter) if kind == "lgb" else model.predict(X[t][m])
    return S


def topk(values, names, k=K_SEL):
    """values > 0 才可入選; 依值由大到小、同值依名稱"""
    c = [(float(v), n) for v, n in zip(values, names) if v > 0]
    return [n for v, n in sorted(c, key=lambda x: (-x[0], x[1]))[:k]]


def score_from_sel(sel, ic_mean, raw, el, days):
    """與 V3 score_from 相同公式: pct rank (可選池內) → z=(r-0.5)/0.2887×sign, 權重 |IC5| 正規化, 覆蓋 ≥ 0.5"""
    T, N = el.shape; S = np.full((T, N), np.nan)
    sel = [n for n in sel if np.isfinite(ic_mean.get(n, np.nan)) and ic_mean[n] != 0]
    if not sel: return S, sel
    w = np.array([abs(ic_mean[n]) for n in sel]); w = w / w.sum()
    acc = np.zeros((len(days), N)); cnt = np.zeros((len(days), N))
    for n, wi in zip(sel, w):
        f = raw[n]
        r = pd.DataFrame(np.where(el[days], f[days], np.nan)).rank(axis=1, pct=True).to_numpy()
        z = (r - 0.5) / 0.2887 * np.sign(ic_mean[n])
        acc += np.nan_to_num(z) * wi; cnt += (~np.isnan(z)) * wi
    with np.errstate(invalid="ignore"):
        S[days] = np.where(cnt >= 0.5, acc / np.where(cnt > 0, cnt, 1), np.nan)
    S[~el] = np.nan
    return S, sel


def run_fold(X, Y, D, fold, ic_cache, which=("lgb", "en", "lasso"), feature_idx=None):
    """一折: 回傳 dict(scores={name: (T,N)}, record, tuning, importance)。不計算任何測试窗 IC。
    X: 排名後特徵 (T,N,F); Y: 排名後標籤 (T,N); D: load_data 輸出 (raw, el, dates, features); ic_cache: DataFrame IC[("pit",5)]"""
    nm, cutoff, a, b = fold
    dates, el = D["dates"], D["el"]
    feats = D["features"] if feature_idx is None else [D["features"][j] for j in feature_idx]
    Xf = X if feature_idx is None else X[:, :, feature_idx]
    tr = fold_days(dates, cutoff); sub, val = split_days(tr)
    test = np.where((dates >= pd.Timestamp(a)) & (dates <= pd.Timestamp(b)))[0]
    Xs, ys, _ = rows(Xf, Y, sub); Xv, yv, gv = rows(Xf, Y, val)
    rec = dict(fold=nm, cutoff=cutoff, n_train_days=len(tr), n_sub_days=len(sub), n_val_days=len(val),
               sub_last=str(dates[sub[-1]].date()), val_first=str(dates[val[0]].date()), val_last=str(dates[val[-1]].date()),
               gap_days=int(val[0] - sub[-1]), test_first=str(dates[test[0]].date()), test_last=str(dates[test[-1]].date()),
               n_sub_rows=len(ys), n_val_rows=len(yv))
    tr_mask = np.zeros(len(dates), bool); tr_mask[tr] = True
    icm = ic_cache.loc[tr_mask].mean()                                   # 方向與權重 (同 F4 來源)
    raw = {n: D["raw"][:, :, D["features"].index(n)] for n in feats}
    out = dict(scores={}, record=rec, tuning=[], importance={})
    if "lgb" in which:
        best, tun, = fit_lgb(Xs, ys, Xv, yv, gv)
        out["tuning"] += [dict(fold=nm, model="lgb", **t) for t in tun]
        bst = best["model"]
        gain = bst.feature_importance("gain", iteration=best["best_iter"])
        out["importance"]["lgb"] = dict(zip(feats, map(float, gain)))
        out["scores"]["LGB_SCORE"] = predict_days(bst, Xf, test, "lgb", best["best_iter"])
        sel = topk(gain, feats)
        out["scores"]["LGB_SEL"], used = score_from_sel(sel, icm, raw, el, test)
        rec.update(lgb_depth=best["depth"], lgb_lr=best["lr"], lgb_iter=best["best_iter"], lgb_val_ic=best["val_ic"],
                   lgb_sel=";".join(used), lgb_n_gain_pos=int((gain > 0).sum()))
        out["model_lgb"] = bst
    for kind, l1, nm_score in (("en", 0.5, "EN_SCORE"), ("lasso", 1.0, "EN_SEL")):
        if kind not in which: continue
        best, tun, nwarn = fit_en(Xs, ys, Xv, yv, gv, l1)
        out["tuning"] += [dict(fold=nm, model=kind, **t) for t in tun]
        rec.update({f"{kind}_alpha": best["alpha"], f"{kind}_val_ic": best["val_ic"], f"{kind}_nnz": best["nnz"], f"{kind}_conv_warn": nwarn})
        if kind == "en":
            out["scores"]["EN_SCORE"] = predict_days(best["model"], Xf, test, "en")
        else:
            coef = np.abs(best["model"].coef_)
            out["importance"]["lasso"] = dict(zip(feats, map(float, coef)))
            out["scores"]["EN_SEL"], used = score_from_sel(topk(coef, feats), icm, raw, el, test)
            rec["lasso_sel"] = ";".join(used)
    return out

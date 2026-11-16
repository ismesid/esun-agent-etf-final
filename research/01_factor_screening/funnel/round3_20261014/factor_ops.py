"""時序 / 截面運算子。所有輸入皆為 wide DataFrame (index=日期, columns=代號)。
時序運算只用 t 及以前的資料 (rolling 視窗向後看), 不含未來資料。"""
import numpy as np, pandas as pd
from numpy.lib.stride_tricks import sliding_window_view as swv

EPS = 1e-12


# ---------- 時序 ----------
def ref(x, d):            # 過去 d 天的值 (qlib Ref(x, d), d>0)
    return x.shift(d)

def delta(x, d):
    return x - x.shift(d)

def ts_mean(x, d):
    return x.rolling(d, min_periods=d).mean()

def ts_sum(x, d):
    return x.rolling(d, min_periods=d).sum()

def ts_std(x, d):
    return x.rolling(d, min_periods=d).std()

def ts_max(x, d):
    return x.rolling(d, min_periods=d).max()

def ts_min(x, d):
    return x.rolling(d, min_periods=d).min()

def ts_quantile(x, d, q):
    return x.rolling(d, min_periods=d).quantile(q)

def ts_rank(x, d):        # 今天的值在過去 d 天的百分位 (qlib Rank)
    return x.rolling(d, min_periods=d).rank(pct=True)

def ts_corr(x, y, d):
    r = x.rolling(d, min_periods=d).corr(y)
    return r.replace([np.inf, -np.inf], np.nan)

def ts_cov(x, y, d):
    return x.rolling(d, min_periods=d).cov(y)

def _win(x, d):
    a = x.to_numpy(dtype=float)
    w = swv(a, d, axis=0)            # shape (T-d+1, N, d)
    return a, w

def _pad(x, res, d):
    out = np.full(x.shape, np.nan)
    out[d - 1:] = res
    return pd.DataFrame(out, index=x.index, columns=x.columns)

def ts_argmax(x, d):      # 1..d, 1 = 視窗最舊那天 (qlib IdxMax)
    a, w = _win(x, d)
    bad = np.isnan(w).any(-1)
    r = np.nanargmax(np.where(np.isnan(w), -np.inf, w), -1).astype(float) + 1
    r[bad] = np.nan
    return _pad(x, r, d)

def ts_argmin(x, d):
    a, w = _win(x, d)
    bad = np.isnan(w).any(-1)
    r = np.nanargmin(np.where(np.isnan(w), np.inf, w), -1).astype(float) + 1
    r[bad] = np.nan
    return _pad(x, r, d)

def _linreg(x, d):
    """對 t=1..d 做 y 的 OLS, 回傳 slope, r2, 最後一點殘差"""
    a, w = _win(x, d)
    t = np.arange(1, d + 1, dtype=float)
    tm = t.mean(); tv = ((t - tm) ** 2).sum()
    ym = w.mean(-1)
    cov = ((w - ym[..., None]) * (t - tm)).sum(-1)
    slope = cov / tv
    intercept = ym - slope * tm
    fit = intercept[..., None] + slope[..., None] * t
    ss_res = ((w - fit) ** 2).sum(-1)
    ss_tot = ((w - ym[..., None]) ** 2).sum(-1)
    r2 = 1 - ss_res / (ss_tot + EPS)
    resi = w[..., -1] - fit[..., -1]
    return _pad(x, slope, d), _pad(x, r2, d), _pad(x, resi, d)

def decay_linear(x, d):
    w = np.arange(1, d + 1, dtype=float); w /= w.sum()
    a, win = _win(x, d)
    return _pad(x, (win * w).sum(-1), d)

def ts_skew(x, d):
    return x.rolling(d, min_periods=d).skew()


# ---------- 截面 ----------
def cs_rank(x):
    return x.rank(axis=1, pct=True)

def cs_scale(x, a=1.0):
    return x.div(x.abs().sum(axis=1) + EPS, axis=0) * a

def sign(x):
    return np.sign(x)

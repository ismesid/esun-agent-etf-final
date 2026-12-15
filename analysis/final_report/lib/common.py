"""期末 v2 共用計算：E0 連續日報酬、個股標籤、自算風險特徵、IC 與 Newey–West。"""
from __future__ import annotations
import os
import numpy as np, pandas as pd
import bridge as B

H = 24


def e0_continuous(md):
    """PLAN §1＋修訂一：連續 E0（λ=0、n=22）研究用假想基準：research_total_return、DQ 後續跑。回傳 Series m_t。"""
    end = md.dates[-1]
    f = os.path.join(B.OUT, f"e0_continuous_v3_{end.date()}.parquet")
    if os.path.exists(f):
        return pd.read_parquet(f)["m"]
    zero = np.where(md.eligible, 0.0, np.nan)
    start = md.dates[md.dates <= pd.Timestamp("2018-08-01")][-1]       # 決策日 7/31，8/1 第一個結算日
    o, st = B.simulate(md, zero, start, end, B.cfg(lam=0.0), dividend_mode="research_total_return", stop_on_dq=False)
    m = o["ret"].rename("m")
    o[["ret", "warns", "post_dq", "held"] + [c for c in ("valid", "unfilled", "cash_ratio") if c in o]].to_csv(f.replace(".parquet", "_log.csv"))
    assert m.index[-1] == md.dates[-1], "連續 E0 未涵蓋完整研究交易日"
    m.to_frame().to_parquet(f)
    return m


def universe(md):
    """U_d：md.eligible 且市值為正、收盤有效（只用 d 日資訊）。"""
    U = md.eligible & np.isfinite(md.mcap) & (md.mcap > 0) & np.isfinite(md.close)
    return pd.DataFrame(U, index=md.dates, columns=md.codes)


def frame(md, arr):
    return pd.DataFrame(arr, index=md.dates, columns=md.codes)


def stock_returns(P):
    """日報酬（還原收盤）與首日可交易報酬（d+1 VWAP→收盤）。"""
    ac, av = P["aclose"], P["avwap"]
    return ac / ac.shift(1) - 1, ac / av - 1


def labels(P, m, pool):
    """E1 標籤（PLAN §2），index＝決策日 d。
    YR：d+1 VWAP→d+24 收盤；YS：d+1..d+24 中 E0 下跌日的個股日報酬平均（首日用 VWAP→收盤），下跌日<5→NaN；
    YU：同 YS 但取上漲日；MAE：−(d+1..d+24 最低收盤相對 d+1 VWAP 的最大不利變動)。"""
    ac, av = P["aclose"], P["avwap"]
    r, r0 = stock_returns(P)
    dates = ac.index
    mm = m.reindex(dates)
    YR = ac.shift(-H) / av.shift(-1) - 1
    down = (mm < 0).astype(float); up = (mm > 0).astype(float)
    # 第 d+1 天用 r0，其餘 d+2..d+24 用 r
    def cond_mean(mask):
        num = pd.DataFrame(0.0, index=dates, columns=ac.columns); cnt = pd.Series(0.0, index=dates)
        num += r0.shift(-1).mul(mask.shift(-1), axis=0).fillna(0)
        cnt += mask.shift(-1).fillna(0)
        for k in range(2, H + 1):
            num += r.shift(-k).mul(mask.shift(-k), axis=0).fillna(0)
            cnt += mask.shift(-k).fillna(0)
        out = num.div(cnt.where(cnt >= 5), axis=0)
        return out
    YS, YU = cond_mean(down), cond_mean(up)
    lowmin = pd.concat([ac.shift(-k) for k in range(1, H + 1)]).groupby(level=0).min()
    MAE = (lowmin / av.shift(-1) - 1).clip(upper=0)                     # ≤0，越接近 0 越安全
    end_ok = pd.Series(np.arange(len(dates)) + H < len(dates), index=dates)   # 標籤成熟（d+24 在資料內）
    out = {}
    for k, v in dict(YR=YR, YS=YS, YU=YU, MAE=MAE).items():
        v = v.where(pool).where(end_ok, axis=0)
        out[k] = v
    out["label_end"] = pd.Series(dates, index=dates).shift(-H)
    return out


def own_risk(P, m):
    """修訂一：VOL60＝最近 60 日 ret_adj 樣本標準差（需 60 個有效值）；β120＝個股日報酬對連續 E0 含截距 OLS 斜率
    （最近 120 日、≥60 個有效配對）；下跌日 β120＝只取 E0<0 的有效配對（≥20 筆、E0 變異>0）；MDD60＝相對 60 日最高收盤。"""
    r = P["ret_adj"]
    mm = m.reindex(r.index)
    VOL60 = r.rolling(60, min_periods=60).std()
    W = 120
    def beta_on(mask):
        mx = mm.where(mask)
        pair = r.notna() & mx.notna().to_numpy()[:, None]
        R_ = r.where(pair); M_ = pd.DataFrame(np.where(pair, mx.to_numpy()[:, None], np.nan), index=r.index, columns=r.columns)
        n = pair.astype(float).rolling(W, min_periods=1).sum()
        sx = M_.rolling(W, min_periods=1).sum(); sy = R_.rolling(W, min_periods=1).sum()
        sxx = (M_ ** 2).rolling(W, min_periods=1).sum(); sxy = (M_ * R_).rolling(W, min_periods=1).sum()
        varx = sxx / n - (sx / n) ** 2; cov = sxy / n - (sx / n) * (sy / n)
        return cov / varx.where(varx > 1e-12), n
    beta, n_all = beta_on(mm.notna())
    dbeta, n_dn = beta_on(mm < 0)
    ac = P["aclose"]
    mdd60 = (ac / ac.rolling(60, min_periods=40).max() - 1)
    return dict(VOL60=VOL60, BETA120=beta.where(n_all >= 60), DBETA120=dbeta.where(n_dn >= 20), MDD60=mdd60, n_down=n_dn)


def cs_spearman(F, Y):
    """每日橫斷面 Spearman（兩者都有值、至少 20 檔）。"""
    Fr = F.where(Y.notna()).rank(axis=1); Yr = Y.where(F.notna()).rank(axis=1)
    n = Fr.notna().sum(axis=1)
    fc = Fr.sub(Fr.mean(axis=1), axis=0); yc = Yr.sub(Yr.mean(axis=1), axis=0)
    ic = (fc * yc).sum(axis=1) / np.sqrt((fc ** 2).sum(axis=1) * (yc ** 2).sum(axis=1))
    return ic.where(n >= 20)


def nw_t(x, lag):
    x = np.asarray(pd.Series(x).dropna(), float); n = len(x)
    if n < lag + 5:
        return np.nan
    e = x - x.mean(); v = e @ e / n
    for k in range(1, lag + 1):
        v += 2 * (1 - k / (lag + 1)) * (e[k:] @ e[:-k]) / n
    return x.mean() / np.sqrt(v / n)


def resid_cs(F, controls):
    """每日橫斷面把 F 對 controls 做 OLS 取殘差（缺值略過）。"""
    out = pd.DataFrame(np.nan, index=F.index, columns=F.columns)
    for d in F.index:
        y = F.loc[d]; X = pd.concat([c.loc[d] for c in controls], axis=1)
        ok = y.notna() & X.notna().all(axis=1)
        if ok.sum() < 30:
            continue
        A = np.column_stack([np.ones(ok.sum()), X[ok].to_numpy()])
        b, *_ = np.linalg.lstsq(A, y[ok].to_numpy(), rcond=None)
        out.loc[d, ok[ok].index] = y[ok].to_numpy() - A @ b
    return out


def pred_frames(md, cols):
    """Phase 3 predictors → {欄位: DataFrame(日期 × 代碼)}，對齊 md。"""
    x = B.load_predictors(cols)
    return {c: x.pivot(index="date", columns="code", values=c).reindex(index=md.dates, columns=md.codes) for c in cols}


def breadth(P, pool):
    """B_d：PIT 池內還原收盤 < MA20 的比例。"""
    ac = P["aclose"]; below = (ac < ac.rolling(20, min_periods=20).mean()).where(pool & ac.notna())
    return below.mean(axis=1)


def foreign_breadth(fnv, pool):
    """F_d：PIT 池內 F_NETVOL20 < 0 的比例。"""
    x = (fnv < 0).astype(float).where(pool & fnv.notna())
    return x.mean(axis=1)


def past_pct(x, W=252, minp=126):
    """Q_d(x)：x_d 相對 d−W..d−1 的百分位（midrank）。"""
    v = x.to_numpy(float); out = np.full(len(v), np.nan)
    for t in range(len(v)):
        h = v[max(0, t - W):t]; h = h[np.isfinite(h)]
        if len(h) < minp or not np.isfinite(v[t]):
            continue
        out[t] = ((h < v[t]).sum() + 0.5 * (h == v[t]).sum()) / len(h)
    return pd.Series(out, index=x.index)

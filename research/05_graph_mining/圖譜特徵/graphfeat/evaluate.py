"""Daily cross-sectional Rank IC and its significance.

Spearman follows joyce's mvp (src/strategy/backtest.py: average ranks for ties, constant side -> no value),
vectorised over dates.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats


def daily_rank_ic(feature: pd.DataFrame, target: pd.DataFrame, universe=None, min_n: int = 10) -> pd.Series:
    """Spearman correlation between feature and target across stocks, one value per date.

    Only stocks in universe (default: all shared columns) with both values present count; dates with
    fewer than min_n such stocks, or with a constant side, get NaN.
    """
    f, y = feature.align(target, join="inner")
    if universe is not None:
        keep = [c for c in f.columns if c in set(universe)]
        f, y = f[keep], y[keep]
    ok = f.notna() & y.notna()
    fr = f.where(ok).rank(axis=1)
    yr = y.where(ok).rank(axis=1)
    fr = fr.sub(fr.mean(axis=1), axis=0)
    yr = yr.sub(yr.mean(axis=1), axis=0)
    den = np.sqrt((fr**2).sum(axis=1) * (yr**2).sum(axis=1))
    ic = (fr * yr).sum(axis=1) / den.where(den > 0)
    return ic.where(ok.sum(axis=1) >= min_n)


def forward_sum(returns: pd.DataFrame, h: int, start: int = 1) -> pd.DataFrame:
    """label[t] = returns[t+start] + ... + returns[t+start+h-1], counted in rows; NaN if the window is incomplete."""
    return sum(returns.shift(-(start + k)) for k in range(h))


def nw_se(x, lags: int) -> float:
    """Newey-West (Bartlett) standard error of the mean of a series; NaNs dropped."""
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    n = len(x)
    e = x - x.mean()
    s = e @ e / n
    for k in range(1, lags + 1):
        s += 2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n
    return float(np.sqrt(s / n))


def summarize(ic: pd.Series) -> dict:
    """Mean daily IC and its test. The test averages the daily IC within each calendar month and runs a
    t-test on the monthly means (df = months - 1). On the synthetic null over the 19-month trial window
    (段0_模擬結果.md) it rejected 3-8% with overlapping 5-day labels; for monthly-updated features with a
    persistent return drift, Newey-West with h - 1 lags rejected 13% and the naive daily t-test 42%.
    """
    x = ic.dropna()
    m = x.groupby(x.index.to_period("M")).mean()
    t = m.mean() / (m.std() / np.sqrt(len(m)))
    return {"mean": x.mean(), "std": x.std(), "icir": x.mean() / x.std(), "n_days": len(x),
            "n_months": len(m), "t_month": t, "p_month": 2 * stats.t.sf(abs(t), len(m) - 1)}


def lag_curve(feature: pd.DataFrame, returns: pd.DataFrame, lags, universe=None, min_n: int = 10) -> pd.DataFrame:
    """IC of feature[t] against the single-day return returns[t + lag], for each lag (§4.1 版本 B2)."""
    rows = {}
    for lag in lags:
        rows[lag] = summarize(daily_rank_ic(feature, returns.shift(-lag), universe, min_n))
    return pd.DataFrame(rows).T

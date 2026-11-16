"""Marginal effect of a neighbour feature on the next-5-session return, controlling for what the stock itself
and its sector already did (圖探勘交付文件 section 7: 漏斗第 4 關要的是邊際 IC).

Each date: rank the label, the feature and every control across the tradables that have all of them, turn the
ranks into z-scores, and regress the label on feature + controls (OLS, no intercept needed after centring).
The feature's slope is a standardised partial rank effect. The test is the same as graphfeat.evaluate.summarize:
average the daily slopes within calendar months, t-test the monthly means (df = months - 1).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import rankdata

from .evaluate import summarize


def _z(a: np.ndarray) -> np.ndarray | None:
    r = rankdata(a)
    s = r.std()
    return None if s == 0 else (r - r.mean()) / s


def fm_slopes(label: pd.DataFrame, feature: pd.DataFrame, controls: list[pd.DataFrame], min_n: int = 15) -> pd.DataFrame:
    """Per date: slope of the feature (first row of the result's 'slope'), the plain Spearman IC against the label,
    and the number of stocks used. All frames share the index (decision dates) and columns (tradables)."""
    idx = feature.index
    F = feature.to_numpy(float)
    Y = label.reindex(index=idx, columns=feature.columns).to_numpy(float)
    C = [c.reindex(index=idx, columns=feature.columns).to_numpy(float) for c in controls]
    slope = np.full(len(idx), np.nan)
    ic = np.full(len(idx), np.nan)
    n_used = np.zeros(len(idx), dtype=int)
    k = 1 + len(C)
    for d in range(len(idx)):
        ok = ~np.isnan(F[d]) & ~np.isnan(Y[d])
        for c in C:
            ok &= ~np.isnan(c[d])
        n = int(ok.sum())
        n_used[d] = n
        if n < max(min_n, 3 * k):
            continue
        y, f = _z(Y[d][ok]), _z(F[d][ok])
        zc = [_z(c[d][ok]) for c in C]
        if y is None or f is None or any(z is None for z in zc):
            continue
        X = np.column_stack([f] + zc)
        beta = np.linalg.lstsq(X, y, rcond=None)[0]
        slope[d] = beta[0]
        ic[d] = float(f @ y) / n  # z-scored ranks: mean product = Spearman correlation
    return pd.DataFrame({"slope": slope, "ic": ic, "n": n_used}, index=idx)


def summarize_slopes(res: pd.DataFrame) -> dict:
    """Monthly-mean t-test of the slope (the registered statistic) and the same for the plain IC (descriptive)."""
    s, i = summarize(res["slope"]), summarize(res["ic"])
    return {"slope": s["mean"], "t": s["t_month"], "p": s["p_month"], "months": s["n_months"], "days": s["n_days"],
            "ic": i["mean"], "ic_t": i["t_month"], "mean_n": float(res["n"][res["slope"].notna()].mean())}

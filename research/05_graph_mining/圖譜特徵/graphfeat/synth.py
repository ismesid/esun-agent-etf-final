"""Synthetic supply-chain world with a planted answer, for checking the pipeline itself (圖探勘交接文件 §4.3).

Economy: every year each tradable node buys from a few suppliers; a share `turnover` of those links is
replaced each year. The supplier links of year y are disclosed in an annual report uploaded between
mid-April and May of y+1 (one upload date per reporter), which is how edges.csv is built for real.
Returns: return[t + lag, i] = beta * truth[t, i] + noise (+ an optional slow stock-level drift), where
truth[t, i] is the mean value of i's *current-year* suppliers. With turnover > 0 the point-in-time edges
are stale, so they recover less than the truth; edges_leaky uses each report during the year it
describes (before it exists) and should recover all of it.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class World:
    tradable: list
    values: pd.DataFrame       # dates x nodes, usable at the index date
    returns: pd.DataFrame      # dates x tradable, return realised on the index date
    edges: pd.DataFrame        # disclosed rows, edges.csv columns used by the pipeline
    edges_leaky: pd.DataFrame  # same rows, active during the year they describe
    truth: pd.DataFrame        # dates x tradable, planted driver (NaN when no supplier)


def make_world(n_trad=100, n_other=150, start="2021-01-01", end="2024-12-31", k_mean=2.0, turnover=0.0,
               beta=0.0, lag=1, monthly=False, drift_sd=0.0, seed=0) -> World:
    rng = np.random.default_rng(seed)
    trad = [f"T{i:03d}" for i in range(n_trad)]
    nodes = trad + [f"X{i:03d}" for i in range(n_other)]
    N = len(nodes)
    dates = pd.bdate_range(start, end)
    T = len(dates)
    y0, y1 = dates[0].year, dates[-1].year

    def others(i, exclude=()):
        return [j for j in range(N) if j != i and j not in exclude]

    sup = {}
    cur = [set(rng.choice(others(i), size=rng.poisson(k_mean), replace=False).tolist()) for i in range(n_trad)]
    for y in range(y0 - 2, y1 + 1):
        if y > y0 - 2:
            nxt = []
            for i, s in enumerate(cur):
                keep = {j for j in s if rng.random() >= turnover}
                add = rng.choice(others(i, s), size=len(s) - len(keep), replace=False).tolist()
                nxt.append(keep | set(add))
            cur = nxt
        sup[y] = cur

    upload = {ry: rng.choice(pd.bdate_range(f"{ry + 1}-04-15", f"{ry + 1}-05-31"), size=n_trad)
              for ry in range(y0 - 2, y1 + 1)}
    rows = []
    for ry in range(y0 - 2, y1 + 1):
        for i in range(n_trad):
            vt = upload[ry + 1][i] if ry + 1 in upload else pd.NaT
            rows += [(nodes[j], trad[i], "supplier_of", ry, upload[ry][i], vt) for j in sorted(sup[ry][i])]
    edges = pd.DataFrame(rows, columns=["src", "dst", "relation", "report_year", "valid_from", "valid_to"])
    edges["valid_from"] = pd.to_datetime(edges["valid_from"])
    edges["valid_to"] = pd.to_datetime(edges["valid_to"])
    day = pd.Timedelta(days=1)
    leaky = edges.assign(valid_from=pd.to_datetime(edges["report_year"].astype(str) + "-01-01") - day,
                         valid_to=pd.to_datetime((edges["report_year"] + 1).astype(str) + "-01-01") - day)

    if monthly:  # each node publishes a new value on one of the first 8 business days of every month
        X = np.empty((T, N))
        pos = pd.Series(np.arange(T)).groupby(dates.year * 12 + dates.month).cumcount().to_numpy()
        v = rng.standard_normal(N)
        for t in range(T):
            if pos[t] == 0:
                when = rng.integers(0, 8, N)
            hit = when == pos[t]
            v = v.copy()
            v[hit] = rng.standard_normal(hit.sum())
            X[t] = v
    else:
        X = rng.standard_normal((T, N))

    truth = np.full((T, n_trad), np.nan)
    years = dates.year.to_numpy()
    for y in range(y0, y1 + 1):
        A = np.zeros((n_trad, N))
        for i, s in enumerate(sup[y]):
            A[i, sorted(s)] = 1 / len(s) if s else 0
        has = A.sum(axis=1) > 0
        m = years == y
        truth[np.ix_(m, has)] = X[m] @ A[has].T

    R = noise_returns(T, n_trad, rng, drift_sd)
    R[lag:] += beta * np.nan_to_num(truth[:-lag])

    return World(trad, pd.DataFrame(X, dates, nodes), pd.DataFrame(R, dates, trad), edges, leaky,
                 pd.DataFrame(truth, dates, trad))


def noise_returns(n_days, n_stocks, rng, drift_sd=0.0) -> np.ndarray:
    """N(0,1) daily noise, plus an optional slow stock-level drift (AR(1), rho 0.995, stationary sd drift_sd)
    that keeps the cross-section of returns persistent, as industry and momentum effects do."""
    R = rng.standard_normal((n_days, n_stocks))
    if drift_sd:
        rho = 0.995
        mu = rng.standard_normal(n_stocks) * drift_sd
        for t in range(n_days):
            mu = rho * mu + drift_sd * np.sqrt(1 - rho**2) * rng.standard_normal(n_stocks)
            R[t] += mu
    return R

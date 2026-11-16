"""Node values that travel along edges, defined once for every node (150 or not; 圖探勘交接文件 D5).

Two kinds of value, with different timing:
- daily residual return: one value per local trading session, usable at the first Taiwan decision date
  after that session (every market involved closes before 08:55 Taipei the next morning). A decision date
  receives the sum over all sessions since the previous decision date (e.g. Friday's and a TW holiday's US
  sessions both arrive on the next TW trading day); none -> NaN.
- revenue surprise: one value per reported period, usable strictly after its available date (Taiwan monthly
  revenue: the 10th of the next month, the legal deadline; SEC filers: the filing date); it stays in force
  until the next period arrives or it is older than max_age_days.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def tw_returns(close: pd.DataFrame, ex_ref: pd.DataFrame) -> pd.DataFrame:
    """Daily total-return proxy for Taiwan stocks. close: wide (trading date x ticker), unadjusted.
    ex_ref: long (date, ticker, ref) from the ex-rights/ex-dividend tables; on an ex-date the base is the
    exchange's reference price instead of the previous close, so the dividend drop is not a loss.
    After a suspension the return runs from the last traded close."""
    base = close.ffill().shift(1)
    ref = ex_ref.pivot_table(index="date", columns="ticker", values="ref", aggfunc="last")
    ref = ref.reindex(index=close.index, columns=close.columns)
    return close / ref.fillna(base) - 1


def adjustment_factor(close: pd.DataFrame, ex_ref: pd.DataFrame) -> pd.DataFrame:
    """Cumulative back-adjustment factor: prices on and after each ex-date are multiplied by
    previous close / reference price, so a price series times this factor has no dividend drops."""
    prev = close.ffill().shift(1)
    ref = ex_ref.pivot_table(index="date", columns="ticker", values="ref", aggfunc="last")
    ref = ref.reindex(index=close.index, columns=close.columns)
    return (prev / ref).fillna(1.0).cumprod()


def avgprice_label(vwap: pd.DataFrame, factor: pd.DataFrame, h: int) -> pd.DataFrame:
    """M3's label before ranking: buy at the decision day's average price, sell at the average price h
    trading days later (均價到均價), dividends added back through the adjustment factor. Indexed by the
    decision date; NaN when either day has no trade. Ranking makes subtracting a benchmark unnecessary."""
    p = vwap * factor
    return p.shift(-h) / p - 1


def adj_returns(adjclose: pd.DataFrame) -> pd.DataFrame:
    """Returns from split/dividend-adjusted closes (Yahoo adjclose). Later re-adjustments rescale both days
    alike, so the ratio does not change after the fact."""
    return adjclose / adjclose.ffill().shift(1) - 1


def market_residual(ret: pd.DataFrame, market: pd.Series, window: int = 120, min_obs: int = 60) -> pd.DataFrame:
    """r - beta * r_market on one market's calendar, beta from the previous `window` sessions only
    (no intercept). window candidates 60/120/250 are chosen in development (交接文件 §3.3 P1)."""
    m = market.reindex(ret.index)
    var = m.rolling(window, min_periods=min_obs).var().shift(1)
    out = {}
    for c in ret.columns:
        cov = ret[c].rolling(window, min_periods=min_obs).cov(m).shift(1)
        out[c] = ret[c] - cov / var * m
    return pd.DataFrame(out, index=ret.index)


def demean_by_group(panel: pd.DataFrame, groups: dict) -> pd.DataFrame:
    """Subtract, each date, the mean of the node's group (e.g. supply-chain layer) over nodes with a value;
    nodes without a group are left as they are."""
    out = panel.copy()
    by: dict = {}
    for c in panel.columns:
        if groups.get(c) is not None:
            by.setdefault(groups[c], []).append(c)
    for cols in by.values():
        out[cols] = panel[cols].sub(panel[cols].mean(axis=1), axis=0)
    return out


def to_decision_dates(session_values: pd.DataFrame, decisions: pd.DatetimeIndex) -> pd.DataFrame:
    """Sum the values of local sessions d with previous_decision <= d < t onto decision date t.
    The first decision date has no previous one and is left NaN."""
    decisions = pd.DatetimeIndex(decisions)
    pos = decisions.searchsorted(session_values.index, side="right")
    ok = pos < len(decisions)
    v = session_values[ok]
    out = v.groupby(decisions[pos[ok]]).sum(min_count=1).reindex(decisions)
    out.iloc[0] = np.nan
    return out


def step_values(events: pd.DataFrame, decisions: pd.DatetimeIndex, max_age_days: int) -> pd.DataFrame:
    """events: long (node, available, value). At decision t take each node's latest value with
    available < t, dropped once older than max_age_days."""
    decisions = pd.DatetimeIndex(decisions)
    e = events.dropna(subset=["value"]).sort_values("available")
    out = pd.DataFrame(np.nan, index=decisions, columns=sorted(e["node"].unique()))
    for node, g in e.groupby("node"):
        pos = pd.DatetimeIndex(g["available"]).searchsorted(decisions, side="left") - 1
        has = pos >= 0
        vals = np.where(has, g["value"].to_numpy()[np.maximum(pos, 0)], np.nan)
        age = (decisions - pd.DatetimeIndex(g["available"].to_numpy()[np.maximum(pos, 0)])).days
        out[node] = np.where(has & (age <= max_age_days), vals, np.nan)
    return out


def revenue_surprise(rev: pd.DataFrame, season: int = 12, n_yoy: int = 12, sd_window: int = 24,
                     min_hist: int = 12) -> pd.DataFrame:
    """rev: long (node, period, revenue), period = pd.Period (monthly, or quarterly with season=4).

    expected(p) = revenue(p - season) * (1 + mean YoY of the n_yoy periods before p)   (交接文件 §2.2)
    error(p)    = ln(revenue(p) / expected(p))
    surprise(p) = error(p) / std(errors of the sd_window periods before p), needing min_hist of them.
    Returns long (node, period, surprise). n_yoy candidates 3/6/12 are chosen in development (P1).
    """
    out = []
    for node, g in rev.groupby("node"):
        s = g.set_index("period")["revenue"].astype(float)
        s = s[~s.index.duplicated(keep="last")].sort_index()
        s = s.reindex(pd.period_range(s.index.min(), s.index.max(), freq=s.index.freq)).where(lambda x: x > 0)
        last_year = s.shift(season)
        yoy = s / last_year - 1
        expected = last_year * (1 + yoy.shift(1).rolling(n_yoy, min_periods=n_yoy).mean())
        err = np.log(s / expected)
        sd = err.shift(1).rolling(sd_window, min_periods=min_hist).std()
        out.append(pd.DataFrame({"node": node, "period": s.index, "surprise": (err / sd).to_numpy()}))
    return pd.concat(out, ignore_index=True).dropna(subset=["surprise"])

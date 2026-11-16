import numpy as np
import pandas as pd
import pytest

from nodedata.values import (adj_returns, adjustment_factor, avgprice_label, demean_by_group, market_residual,
                             revenue_surprise, step_values, to_decision_dates, tw_returns)

D = pd.to_datetime


def test_ex_dividend_day_uses_the_reference_price_and_suspension_spans_the_gap():
    days = D(["2024-07-01", "2024-07-02", "2024-07-03", "2024-07-04", "2024-07-05"])
    close = pd.DataFrame({"1101": [100.0, 102, 99, np.nan, 101]}, index=days)
    ex = pd.DataFrame({"date": D(["2024-07-03"]), "ticker": ["1101"], "ref": [98.0]})
    r = tw_returns(close, ex)["1101"]
    assert np.isnan(r.iloc[0])
    assert r.iloc[1] == pytest.approx(0.02)
    assert r.iloc[2] == pytest.approx(99 / 98 - 1)   # not 99/102 - 1: the drop is the dividend
    assert np.isnan(r.iloc[3])
    assert r.iloc[4] == pytest.approx(101 / 99 - 1)  # from the last traded close


def test_average_price_label_adds_back_the_dividend():
    days = D(["2024-07-01", "2024-07-02", "2024-07-03"])
    close = pd.DataFrame({"A": [100.0, 100.0, 95.0]}, index=days)
    vwap = pd.DataFrame({"A": [99.0, 100.0, 96.0]}, index=days)
    ex = pd.DataFrame({"date": D(["2024-07-03"]), "ticker": ["A"], "ref": [95.0]})  # 5 dividend, no price move
    f = adjustment_factor(close, ex)
    assert f["A"].tolist() == pytest.approx([1.0, 1.0, 100 / 95])
    lab = avgprice_label(vwap, f, 1)["A"]
    assert lab.iloc[1] == pytest.approx(96 * 100 / 95 / 100 - 1)  # +1.05%, not -4%
    assert np.isnan(lab.iloc[2])


def test_adjusted_returns():
    a = pd.DataFrame({"X": [10.0, 11.0, 9.9]})
    assert adj_returns(a)["X"].tolist()[1:] == pytest.approx([0.1, -0.1])


def test_market_residual_removes_beta_and_never_looks_ahead():
    rng = np.random.default_rng(0)
    idx = pd.bdate_range("2023-01-02", periods=400)
    m = pd.Series(rng.normal(0, 0.01, 400), idx)
    r = pd.DataFrame({"A": 1.5 * m + rng.normal(0, 0.005, 400)}, index=idx)
    e = market_residual(r, m, window=120, min_obs=60)["A"]
    assert e.iloc[:60].isna().all()
    assert abs(np.corrcoef(e.iloc[150:], m.iloc[150:])[0, 1]) < 0.1
    r2 = r.copy()
    r2.iloc[300:] *= 5  # changing the future must not change the past
    assert market_residual(r2, m)["A"].iloc[:300].equals(e.iloc[:300])


def test_demean_by_group_leaves_ungrouped_nodes():
    p = pd.DataFrame({"a": [1.0], "b": [3.0], "c": [10.0]})
    out = demean_by_group(p, {"a": "L1", "b": "L1"})
    assert out.iloc[0].tolist() == [-1.0, 1.0, 10.0]


def test_sessions_are_summed_onto_the_next_decision_date():
    # TW decisions Mon 1/8, Tue 1/9, Thu 1/11 (Wed 1/10 a TW holiday); US sessions Fri 1/5 .. Wed 1/10
    decisions = D(["2024-01-08", "2024-01-09", "2024-01-11"])
    us = pd.DataFrame({"NVDA": [1.0, 2.0, 4.0, 8.0]}, index=D(["2024-01-05", "2024-01-08", "2024-01-09", "2024-01-10"]))
    out = to_decision_dates(us, decisions)["NVDA"]
    assert np.isnan(out.iloc[0])          # first decision: no previous one
    assert out.iloc[1] == 2.0             # Monday's US session, known Tuesday morning
    assert out.iloc[2] == 12.0            # Tuesday's and Wednesday's sessions
    jp = pd.DataFrame({"T": [5.0]}, index=D(["2024-01-08"]))
    assert to_decision_dates(jp, decisions)["T"].isna().tolist() == [True, False, True]  # no session -> NaN


def test_step_values_strictly_after_availability_and_expire():
    ev = pd.DataFrame({"node": ["A", "A"], "available": D(["2024-01-10", "2024-02-10"]), "value": [1.0, 2.0]})
    dec = D(["2024-01-10", "2024-01-11", "2024-02-10", "2024-02-11", "2024-03-25"])
    out = step_values(ev, dec, max_age_days=40)["A"]
    assert np.isnan(out.iloc[0])
    assert out.iloc[1:4].tolist() == [1.0, 1.0, 2.0]
    assert np.isnan(out.iloc[4])  # 44 days old


def test_revenue_surprise_matches_a_direct_computation():
    rng = np.random.default_rng(1)
    periods = pd.period_range("2018-01", "2024-12", freq="M")
    level = 100 * 1.1 ** (np.arange(len(periods)) / 12) * (1 + 0.3 * np.sin(np.arange(len(periods)) * 2 * np.pi / 12))
    rev = level * np.exp(rng.normal(0, 0.05, len(periods)))
    out = revenue_surprise(pd.DataFrame({"node": "X", "period": periods, "revenue": rev}))
    got = out.set_index("period")["surprise"]

    s = pd.Series(rev, periods)
    errs = {}
    for k in range(24, len(periods)):  # straight loop, independent of the vectorised version
        yoy = [s.iloc[j] / s.iloc[j - 12] - 1 for j in range(k - 12, k)]
        errs[periods[k]] = np.log(s.iloc[k] / (s.iloc[k - 12] * (1 + np.mean(yoy))))
    p = periods[60]
    past = [errs[q] for q in periods[36:60]]
    assert got[p] == pytest.approx(errs[p] / np.std(past, ddof=1))


def test_revenue_surprise_uses_calendar_lags_across_gaps_and_ignores_nonpositive():
    periods = pd.period_range("2019-01", "2024-12", freq="M")
    rev = pd.Series(np.linspace(100, 200, len(periods)) * np.exp(np.random.default_rng(2).normal(0, .05, len(periods))), periods)
    full = revenue_surprise(pd.DataFrame({"node": "X", "period": periods, "revenue": rev.values})).set_index("period")
    gap = rev.drop(pd.Period("2022-06", "M"))
    gap[pd.Period("2021-03", "M")] = 0.0
    out = revenue_surprise(pd.DataFrame({"node": "X", "period": gap.index, "revenue": gap.values})).set_index("period")
    assert pd.Period("2022-06", "M") not in out.index
    assert pd.Period("2023-07", "M") in full.index
    assert not np.isinf(out["surprise"]).any()

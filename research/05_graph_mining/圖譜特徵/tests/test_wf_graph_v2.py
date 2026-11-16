"""wf_graph_v2's rebalancing schedule, and that remediation_v1's engine really holds on the empty-score days."""
import numpy as np
import pandas as pd

from wf_graph import F4, score
from wf_graph_v2 import rebalance_rows, thin

from test_wf_graph import EngineConfig, _market, simulate


def test_rebalance_days_are_each_season_start_and_every_fifth_day_after_it():
    d = pd.bdate_range("2019-12-31", periods=60)
    win = [(d[0], d[24]), (d[25], d[49])]
    r = rebalance_rows(d, win)
    assert np.where(r)[0].tolist() == [0, 5, 10, 15, 20, 25, 30, 35, 40, 45]
    assert not r[50:].any()                                   # outside the seasons: never


def test_thin_keeps_scores_only_on_rebalance_rows():
    d = pd.bdate_range("2024-01-01", periods=6)
    S = pd.DataFrame(1.0, index=d, columns=["a", "b"])
    rows = np.array([True, False, False, True, False, False])
    t = thin(S, rows)
    assert t.iloc[[0, 3]].notna().all().all() and t.iloc[[1, 2, 4, 5]].isna().all().all()


def test_the_engine_trades_only_on_rebalance_days_when_scores_are_thinned():
    md, fac = _market(T=40)
    elig = pd.DataFrame(md.eligible, index=md.dates, columns=md.codes)
    S = score(fac, elig, {k: 0.03 for k in list(F4) + ["g"]})
    rows = rebalance_rows(md.dates, [(md.dates[0], md.dates[-1])])
    o, _, _ = simulate(md, thin(S, rows).to_numpy(), md.dates[0], md.dates[-1], EngineConfig(lam=1.0, n=22, robust_sell_failures=1),
                       dividend_mode="official", stop_on_dq=True)
    # row k of o settles the decision taken on day k (trade on day k+1); no trades follow a non-rebalance decision
    traded = o.turnover.to_numpy() > 0
    decided_on = np.arange(len(traded))
    assert traded[rows[decided_on]].all()
    assert not traded[~rows[decided_on]].any()
    daily = simulate(md, S.to_numpy(), md.dates[0], md.dates[-1], EngineConfig(lam=1.0, n=22, robust_sell_failures=1),
                     dividend_mode="official", stop_on_dq=True)[0]
    assert o.turnover.sum() < daily.turnover.sum()

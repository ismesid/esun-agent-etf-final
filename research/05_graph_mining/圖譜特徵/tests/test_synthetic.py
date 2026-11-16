"""Known-answer checks on a synthetic world (圖探勘交接文件 §4.3). Evaluation window = the trial window."""
import numpy as np
import pandas as pd

from graphfeat.evaluate import daily_rank_ic, forward_sum, lag_curve, summarize
from graphfeat.propagate import neighbor_features, permute_nodes
from graphfeat.synth import make_world

EVAL = slice("2023-06-01", "2024-12-31")


def _up(w, edges=None, values=None):
    return neighbor_features(w.edges if edges is None else edges, w.values if values is None else values,
                             w.tradable)["up"].loc[EVAL]


def test_recovers_the_planted_lag_and_size():
    w = make_world(beta=0.3, lag=3, turnover=0.0, seed=1)
    curve = lag_curve(_up(w), w.returns, range(0, 9))
    assert curve["mean"].idxmax() == 3
    assert curve.loc[3, "t_month"] > 10
    assert (curve.drop(3)["t_month"].abs() < 4).all()
    # turnover 0: the disclosed edges are the true edges, so the pipeline must match the planted driver
    oracle = daily_rank_ic(w.truth.loc[EVAL], w.returns.shift(-3)).mean()
    assert abs(curve.loc[3, "mean"] - oracle) < 1e-9


def test_leakage_positive_control():
    # Links change every year; using each annual report before it was uploaded must look better.
    w = make_world(beta=0.3, lag=1, turnover=0.5, seed=2)
    y = w.returns.shift(-1)
    ic_pit = daily_rank_ic(_up(w), y)
    ic_leak = daily_rank_ic(_up(w, edges=w.edges_leaky), y)
    assert summarize(ic_leak - ic_pit)["t_month"] > 5
    assert abs(ic_leak.mean() - daily_rank_ic(w.truth.loc[EVAL], y).mean()) < 1e-9


def test_edge_shuffle_removes_the_signal():
    w = make_world(beta=0.3, lag=1, seed=3)
    y = w.returns.shift(-1)
    assert summarize(daily_rank_ic(_up(w), y))["t_month"] > 10
    shuffled = _up(w, values=permute_nodes(w.values, np.random.default_rng(0)))
    assert abs(summarize(daily_rank_ic(shuffled, y))["t_month"]) < 3


def test_null_false_positive_rate_with_monthly_feature_and_overlapping_label():
    # beta = 0, so every rejection is a false positive. Monthly-updated values make the feature persistent,
    # which is where the 5-day overlap bites: the naive daily t must over-reject (control for the check
    # itself) while the monthly-mean t-test stays near 5%.
    w = make_world(beta=0.0, monthly=True, seed=4)
    up = _up(w)
    rng = np.random.default_rng(5)
    R, hits, naive = 200, 0, 0
    for _ in range(R):
        r = pd.DataFrame(rng.standard_normal(w.returns.shape), w.returns.index, w.returns.columns)
        ic = daily_rank_ic(up, forward_sum(r, 5)).dropna()
        hits += summarize(ic)["p_month"] < 0.05
        naive += abs(ic.mean() / (ic.std() / np.sqrt(len(ic)))) > 1.96
    assert 0.01 <= hits / R <= 0.10
    assert naive / R > 0.2

import numpy as np
import pandas as pd
import pytest

from graphfeat.evaluate import daily_rank_ic
from graphfeat.marginal import fm_slopes, summarize_slopes as run_test

N, T = 60, 400
IDX = pd.bdate_range("2020-01-01", periods=T)
COLS = [f"s{i}" for i in range(N)]


def _frame(rng):
    return pd.DataFrame(rng.standard_normal((T, N)), index=IDX, columns=COLS)


def test_planted_feature_effect_is_recovered_and_a_null_feature_is_not():
    rng = np.random.default_rng(0)
    own, feat, noise, null = _frame(rng), _frame(rng), _frame(rng), _frame(rng)
    y = 0.3 * feat + noise
    res = fm_slopes(y, feat, [own])
    out = run_test(res)
    assert 0.2 < out["slope"] < 0.4 and out["t"] > 8
    assert abs(run_test(fm_slopes(y, null, [own]))["t"]) < 3
    assert res["n"].min() == N


def test_controls_absorb_a_confound_that_raw_ic_picks_up():
    """The label follows the stock's own past return; the neighbour feature is correlated with that past return but
    has no effect of its own. Raw IC is clearly positive, the marginal slope is not."""
    rng = np.random.default_rng(1)
    own = _frame(rng)
    feat = 0.7 * own + 0.7 * _frame(rng)
    y = 0.5 * own + _frame(rng)
    raw = run_test(fm_slopes(y, feat, []))
    ctl = run_test(fm_slopes(y, feat, [own]))
    assert raw["t"] > 8 and abs(ctl["t"]) < 3


def test_plain_ic_column_equals_the_existing_daily_rank_ic():
    rng = np.random.default_rng(2)
    feat, y = _frame(rng), _frame(rng)
    res = fm_slopes(y, feat, [])
    ref = daily_rank_ic(feat, y, min_n=15)
    np.testing.assert_allclose(res["ic"].to_numpy(), ref.to_numpy(), atol=1e-12)


def test_dates_with_too_few_stocks_or_a_constant_side_give_nan_not_zero():
    rng = np.random.default_rng(3)
    feat, y = _frame(rng), _frame(rng)
    feat.iloc[0, :] = np.nan
    feat.iloc[1, 10:] = np.nan          # 10 stocks left, below min_n
    feat.iloc[2, :] = 1.0               # constant feature
    res = fm_slopes(y, feat, [])
    assert res["slope"].iloc[:3].isna().all()
    assert res["slope"].iloc[3:].notna().all()


def test_a_stock_missing_any_control_is_dropped_from_that_date():
    rng = np.random.default_rng(4)
    feat, y, c = _frame(rng), _frame(rng), _frame(rng)
    c.iloc[5, :20] = np.nan
    res = fm_slopes(y, feat, [c])
    assert res["n"].iloc[5] == N - 20 and res["n"].iloc[6] == N

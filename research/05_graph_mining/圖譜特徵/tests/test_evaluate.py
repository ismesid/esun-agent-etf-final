import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from graphfeat.evaluate import daily_rank_ic, forward_sum, nw_se, summarize

JOYCE = Path(__file__).resolve().parents[3] / "joyce's mvp"


def test_worked_example_from_alpha_chain_doc():
    # 分數到α換算鏈.md §4.2: 5 stocks, 3 days -> daily IC 0.8, -0.5, 0.9; IC 0.4; ICIR about 0.51
    days = pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"])
    cols = list("甲乙丙丁戊")
    score = pd.DataFrame([[5, 4, 3, 2, 1]] * 3, days, cols)
    label = pd.DataFrame([[4, 5, 3, 1, 2], [2, 1, 5, 4, 3], [5, 3, 4, 2, 1]], days, cols)
    ic = daily_rank_ic(score, label, min_n=5)
    assert ic.round(10).tolist() == [0.8, -0.5, 0.9]
    s = summarize(ic)
    assert s["mean"] == pytest.approx(0.4)
    assert s["icir"] == pytest.approx(0.512, abs=1e-3)


def _ties_and_gaps():
    rng = np.random.default_rng(0)
    f = pd.DataFrame(rng.integers(0, 6, (40, 25)).astype(float))
    y = pd.DataFrame(rng.standard_normal((40, 25)))
    f[f == 5] = np.nan
    y.iloc[::7, 3] = np.nan
    return f, y


def test_matches_scipy_spearman_with_ties_and_gaps():
    f, y = _ties_and_gaps()
    ic = daily_rank_ic(f, y, min_n=3)
    for t in range(len(f)):
        ok = f.iloc[t].notna() & y.iloc[t].notna()
        assert ic.iloc[t] == pytest.approx(stats.spearmanr(f.iloc[t][ok], y.iloc[t][ok]).statistic)


def test_matches_joyce_mvp_spearman():
    sys.path.insert(0, str(JOYCE))
    try:
        from src.strategy.backtest import spearman
    except ImportError as e:
        pytest.skip(f"joyce's mvp not importable: {e}")
    finally:
        sys.path.remove(str(JOYCE))
    f, y = _ties_and_gaps()
    ic = daily_rank_ic(f, y, min_n=3)
    for t in range(len(f)):
        ok = f.iloc[t].notna() & y.iloc[t].notna()
        assert ic.iloc[t] == pytest.approx(spearman(f.iloc[t][ok].tolist(), y.iloc[t][ok].tolist()))


def test_constant_side_or_too_few_stocks_gives_nan():
    d = pd.to_datetime(["2024-01-02", "2024-01-03"])
    f = pd.DataFrame([[1, 1, 1, 1], [1, 2, 3, 4]], d)
    y = pd.DataFrame([[1, 2, 3, 4], [1, 2, np.nan, np.nan]], d)
    assert daily_rank_ic(f, y, min_n=3).isna().all()


def test_universe_limits_the_cross_section():
    d = pd.to_datetime(["2024-01-02"])
    f = pd.DataFrame([[1, 2, 3, 4]], d, list("abcd"))
    y = pd.DataFrame([[1, 2, 3, -9]], d, list("abcd"))
    assert daily_rank_ic(f, y, universe="abc", min_n=3).iloc[0] == pytest.approx(1.0)
    assert daily_rank_ic(f, y, min_n=3).iloc[0] < 1.0


def test_forward_sum():
    r = pd.DataFrame({"a": [1.0, 2, 3, 4, 5]})
    out = forward_sum(r, 2)["a"].tolist()
    assert out[:3] == [5, 7, 9] and np.isnan(out[3:]).all()


def test_nw_se_without_lags_is_the_plain_standard_error():
    x = np.random.default_rng(1).standard_normal(200)
    assert nw_se(x, 0) == pytest.approx(x.std() / np.sqrt(200))
    trend = np.cumsum(x)  # strongly autocorrelated -> the HAC error must be larger
    assert nw_se(trend, 10) > nw_se(trend, 0)

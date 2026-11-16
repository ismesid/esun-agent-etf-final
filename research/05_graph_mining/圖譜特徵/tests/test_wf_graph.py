"""wf_graph's pieces on synthetic data; the end-to-end case runs remediation_v1's own engine (in git, no external data)."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from wf_graph import F4, block_boot, ic5, load_rv, score, seasons, shuffle_within_dates, train_mask, verdict

RV = Path(__file__).resolve().parents[4] / "remediation_v1"  # archive/TZZ/圖譜特徵/tests -> repo root
rv = load_rv(RV)
EngineConfig = rv("engine.decide").EngineConfig
MarketData = rv("engine.market").MarketData
simulate = rv("engine.run").simulate
FX = rv("live.factors")


def _panel(T=30, n=12, seed=0, nan=0.2):
    rng = np.random.default_rng(seed)
    idx, cols = pd.bdate_range("2024-01-01", periods=T), [str(1101 + k) for k in range(n)]
    f = lambda: pd.DataFrame(np.where(rng.random((T, n)) < nan, np.nan, rng.normal(size=(T, n))), index=idx, columns=cols)
    elig = pd.DataFrame(rng.random((T, n)) > 0.1, index=idx, columns=cols)
    return f, elig


def test_score_equals_remediation_score_from_factors_for_f4():
    f, elig = _panel()
    fac = {n: f().astype("float32").astype(float) for n in F4}
    w = {"DY": 0.035, "F_HOLD": 0.029, "REV_YOY_Z": 0.024, "CNTD60": 0.028}
    ours = score(fac, elig, w)
    theirs = FX.score_from_factors(fac, elig, w)
    pd.testing.assert_frame_equal(ours, theirs)


def test_score_averages_the_factors_a_stock_has_and_needs_half_the_weight():
    idx, cols = pd.bdate_range("2024-01-01", periods=1), ["a", "b", "c"]
    A = pd.DataFrame([[1.0, 2.0, np.nan]], index=idx, columns=cols)
    B = pd.DataFrame([[np.nan, 1.0, 2.0]], index=idx, columns=cols)
    elig = pd.DataFrame(True, index=idx, columns=cols)
    s = score({"A": A, "B": B}, elig, {"A": 0.6, "B": 0.4})
    zA = (pd.Series([0.5, 1.0]) - 0.5) / 0.2887  # ranks among a, b
    assert s.loc[idx[0], "a"] == pytest.approx(zA[0])            # only A (0.6 >= 0.5)
    assert np.isnan(s.loc[idx[0], "c"])                           # only B (0.4 < 0.5)
    zB_b = (0.5 - 0.5) / 0.2887
    assert s.loc[idx[0], "b"] == pytest.approx(0.6 * zA[1] + 0.4 * zB_b)


def test_ineligible_stocks_get_no_score_and_do_not_enter_the_ranks():
    idx, cols = pd.bdate_range("2024-01-01", periods=1), ["a", "b", "c"]
    A = pd.DataFrame([[1.0, 2.0, 3.0]], index=idx, columns=cols)
    elig = pd.DataFrame([[True, True, False]], index=idx, columns=cols)
    s = score({"A": A}, elig, {"A": 1.0})
    assert np.isnan(s.loc[idx[0], "c"]) and s.loc[idx[0], "b"] == pytest.approx(0.5 / 0.2887)


def test_training_rows_start_in_2018_08_and_stop_21_rows_before_the_cutoff():
    d = pd.bdate_range("2018-06-01", "2020-03-31")
    m = train_mask(d, "2019-12-31")
    ci = int(np.searchsorted(d.values, np.datetime64("2019-12-31"), side="right")) - 1
    assert d[m].min() >= pd.Timestamp("2018-08-01")
    assert np.where(m)[0].max() == ci - 21


def test_ic5_is_plus_one_for_the_label_itself_and_minus_one_reversed():
    f, elig = _panel(nan=0.0)
    y = f()
    rows = np.ones(len(y), bool)
    assert ic5(y, y, elig, rows) == pytest.approx(1.0)
    assert ic5(-y, y, elig, rows) == pytest.approx(-1.0)


def test_ic5_only_uses_the_rows_and_pairs_it_is_given():
    f, elig = _panel(nan=0.0)
    y, x = f(), f()
    rows = np.zeros(len(y), bool)
    rows[:10] = True
    x2 = x.copy()
    x2.iloc[10:] = -y.iloc[10:]                                 # later rows changed: must not matter
    assert ic5(x, y, elig, rows) == pytest.approx(ic5(x2, y, elig, rows))


def test_placebo_shuffle_keeps_cells_and_values_of_each_date_and_leaves_other_dates():
    f, elig = _panel()
    x = f()
    rows = np.zeros(len(x), bool)
    rows[5:15] = True
    s = shuffle_within_dates(x, elig, rows, np.random.default_rng(1))
    present = elig & x.notna()
    for k in range(len(x)):
        a, b = x.iloc[k], s.iloc[k]
        if rows[k]:
            assert (b[present.iloc[k]].sort_values().values == a[present.iloc[k]].sort_values().values).all()
            pd.testing.assert_series_equal(b[~present.iloc[k]], a[~present.iloc[k]])
        else:
            pd.testing.assert_series_equal(b, a)
    assert not s.iloc[5:15].equals(x.iloc[5:15])


def test_seasons_are_25_trading_days_and_never_run_past_the_end():
    d = pd.bdate_range("2019-12-31", periods=130)
    w = seasons(d, "2019-12-31", d[110])
    assert len(w) == 4 and all((d.get_loc(b) - d.get_loc(a)) == 24 for a, b in w)
    assert w[1][0] == d[25] and w[-1][1] <= d[110]


def test_block_bootstrap_is_reproducible():
    x = np.random.default_rng(0).normal(size=48)
    assert np.array_equal(block_boot(x, B=200), block_boot(x, B=200))


def test_verdict_needs_every_condition():
    good = dict(mean=0.002, p_one_sided=0.01, mean_first_half=0.001, mean_second_half=0.003)
    assert verdict(good, [0.0] * 40, warns=0, dq=0)["passed"]
    assert not verdict(good | dict(p_one_sided=0.2), [0.0] * 40, 0, 0)["passed"]
    assert not verdict(good | dict(mean_first_half=-0.001), [0.0] * 40, 0, 0)["passed"]
    assert not verdict(good, [0.003] * 40, 0, 0)["passed"]          # placebo as good as the real values
    assert not verdict(good, [0.0] * 40, warns=1, dq=0)["passed"]
    assert verdict(good, [0.0] * 40, 0, 0)["p_placebo"] == pytest.approx(1 / 41)


# ------------------------------------------------------------------ end to end in the real engine
def _market(T=70, n=40, seed=3, strength=0.01, rho=0.95):
    """A persistent 'graph' value g drives the return after the fill: the engine decides on d and fills at d+1's
    average price, so g[d] moves the close of d+2. The four F4 columns are pure noise."""
    rng = np.random.default_rng(seed)
    g = np.zeros((T, n))
    g[0] = rng.normal(size=n)
    for t in range(1, T):
        g[t] = rho * g[t - 1] + np.sqrt(1 - rho ** 2) * rng.normal(size=n)
    r = np.zeros((T, n))
    r[2:] = strength * g[:-2] + 0.004 * rng.normal(size=(T - 2, n))
    close = 100 * np.cumprod(1 + r, axis=0)
    dates = pd.bdate_range("2024-01-01", periods=T)
    codes = ["2330"] + [str(1101 + k) for k in range(n - 1)]
    md = MarketData(dates=dates, codes=codes, close=close, vwap=close.copy(), halt=np.zeros((T, n), bool),
                    mcap=np.ones((T, n)) * 1e5, eligible=np.ones((T, n), bool), next_ref=close.copy(),
                    next_up=close * 1.1, next_dn=close * 0.9, ca_cash=np.zeros((T, n)), ca_ratio=np.ones((T, n)),
                    ca_unclassified=np.zeros((T, n), bool))
    md.member = np.ones((T, n), bool)
    fac = {k: pd.DataFrame(rng.normal(size=(T, n)), index=dates, columns=codes) for k in F4}
    fac["g"] = pd.DataFrame(g, index=dates, columns=codes)
    return md, fac


def _final_nav(md, S):
    o, _, _ = simulate(md, S.to_numpy(), md.dates[0], md.dates[-1], EngineConfig(lam=1.0, n=22, robust_sell_failures=1),
                       dividend_mode="official", stop_on_dq=True)
    return o.nav_plus_pot.iloc[-1]


def test_a_planted_graph_signal_beats_f4_in_the_engine_and_its_shuffle_does_not():
    md, fac = _market()
    elig = pd.DataFrame(md.eligible, index=md.dates, columns=md.codes)
    w = {k: 0.03 for k in F4}
    f4 = _final_nav(md, score({k: fac[k] for k in F4}, elig, w))
    f4g = _final_nav(md, score(fac, elig, w | {"g": 0.03}))
    shuffled = dict(fac) | {"g": shuffle_within_dates(fac["g"], elig, np.ones(len(md.dates), bool), np.random.default_rng(7))}
    f4g_placebo = _final_nav(md, score(shuffled, elig, w | {"g": 0.03}))
    assert f4g > f4 * 1.01
    assert f4g > f4g_placebo * 1.01

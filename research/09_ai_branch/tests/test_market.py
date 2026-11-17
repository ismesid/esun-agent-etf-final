"""行情與四因子：重算的四因子分數與研究版（outputs/p3/wf_scores.pkl）一致；評分報酬只用決定日之後"""
import os
import numpy as np, pandas as pd
import pytest
import common as C
import market as M


@pytest.mark.parametrize("asof", ["2026-09-15", "2026-10-14"])
def test_f4_matches_research(asof):
    w = pd.read_pickle(os.path.join(C.RV, "outputs", "p3", "wf_scores.pkl"))
    ref = pd.DataFrame(w["scores"]["F4"], index=w["dates"], columns=w["codes"]).loc[asof].reindex(C.codes150())
    s = M.day_inputs(asof)["score"].reindex(C.codes150())
    ok = s.notna() & ref.notna()
    assert ok.sum() >= 140
    assert s[ok].rank().corr(ref[ok].rank()) > 0.999


def test_fwd_ret_definition():
    asof = "2026-09-15"
    pp = M.price_panel()
    d1, d6 = C.next_td(asof), C.td_shift(C.next_td(asof), 5)
    f = M.fwd_ret(asof, 5)
    exp = pp["adj_vwap"].loc[d6] / pp["adj_vwap"].loc[d1] - 1
    assert np.allclose(f.dropna(), exp.dropna())
    assert M.fwd_ret(M.last_price_day(), 5) is None


def test_market_table_no_future():
    """market_table 只依賴 ≤ asof 的列"""
    asof = "2026-09-15"
    a = M.market_table(asof)
    pp0 = M._PP
    pp = {k: v.copy() for k, v in M.price_panel().items()}
    for v in pp.values():
        v.loc[v.index > pd.Timestamp(asof)] = np.nan
    M._PP = pp
    try:
        b = M.market_table(asof)
    finally:
        M._PP = pp0
    pd.testing.assert_frame_equal(a, b)

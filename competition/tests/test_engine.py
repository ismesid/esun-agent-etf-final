"""
Phase 2 必要測試 (合成市場; 真實資料版在 test_engine_real.py)。
對應 prompt Phase 2「必要測試」1–8 及 RM-xx。
"""
import ast, copy, math, os, sys
import numpy as np, pandas as pd, pytest
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.engine.market import MarketData, limit_prices_from_ref, tick_size
from src.engine.snapshot import build_asof_snapshot
from src.engine.decide import decide, LedgerState, EngineConfig, LOT, FrozenOrders, _freeze
from src.engine.settle import settle
from src.engine.run import simulate

B, S = 0.001425, 0.004425


def make_md(T=6, n=40, price=100.0, seed=0, vwap=None, close=None, mcap=None):
    codes = ["2330"] + [str(1101 + k) for k in range(n - 1)]
    dates = pd.bdate_range("2024-01-01", periods=T)
    close = np.full((T, n), price) if close is None else close
    vwap = close.copy() if vwap is None else vwap
    mcap = (np.linspace(2, 1, n)[None, :] * np.ones((T, 1)) * 1e5) if mcap is None else mcap
    md = MarketData(dates=dates, codes=codes, close=close.astype(float), vwap=vwap.astype(float), halt=~np.isfinite(close),
                    mcap=mcap, eligible=np.isfinite(close), next_ref=close.copy(), next_up=close * 1.1, next_dn=close * 0.9,
                    ca_cash=np.zeros((T, n)), ca_ratio=np.ones((T, n)), ca_unclassified=np.zeros((T, n), bool))
    md.member = np.ones((T, n), bool)
    return md


def scores_for(md, seed=1):
    return np.random.default_rng(seed).normal(size=(md.T, len(md.codes)))


def cfg(**kw):
    return EngineConfig(**{**dict(n=22), **kw})


# ---------------------------------------------------------------- 1. 因果/不可變
def test_decide_module_isolation():
    """decide.py 不得匯入 market/settle/run, 也不得出現 MarketData 名稱 (RM-02)"""
    src = open(os.path.join(RV, "src", "engine", "decide.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    imported = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names} | \
               {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert not any(x in imported for x in ("market", "settle", "run", ".market", ".settle")), imported
    assert "MarketData" not in src and "vwap" not in src


def test_snapshot_no_future_rows():
    md = make_md(T=10); snap = build_asof_snapshot(md, 4, scores_for(md), "2024-01-08")
    for f in ("close", "halt", "mcap", "eligible", "score", "up", "dn"):
        a = getattr(snap, f); assert a.ndim == 1 and not a.flags.writeable
    assert not hasattr(snap, "md") and "MarketData" not in repr(type(snap).__dict__)


def _perturb_future(md, i, rng):
    m2 = copy.deepcopy(md)
    for f in ("close", "vwap", "mcap", "next_ref", "next_up", "next_dn"):
        x = getattr(m2, f); x[i + 1:] = x[i + 1:] * rng.uniform(0.5, 1.5, x[i + 1:].shape)
    h = rng.random(m2.halt[i + 1:].shape) < 0.3
    m2.halt[i + 1:] = h; m2.close[i + 1:][h] = np.nan; m2.vwap[i + 1:][h] = np.nan
    m2.ca_cash[i + 1:] = rng.uniform(0, 5, m2.ca_cash[i + 1:].shape)
    m2.__post_init__()
    return m2


def test_future_perturbation_synthetic():
    md = make_md(T=12); sc = scores_for(md); rng = np.random.default_rng(7)
    st = LedgerState(shares={c: 5000 for c in md.codes[:21]}, cash=3e6)
    for i in range(1, 10):
        a = decide(build_asof_snapshot(md, i, sc, "x"), st, cfg())
        m2 = _perturb_future(md, i, rng); sc2 = sc.copy(); sc2[i + 1:] = rng.normal(size=sc2[i + 1:].shape)
        b = decide(build_asof_snapshot(m2, i, sc2, "x"), st, cfg())
        assert a.sha256 == b.sha256 and a.canonical_json == b.canonical_json


@pytest.mark.parametrize("sell_vwap", [90.0, 100.0, 110.0])
def test_probe_three_sell_prices(sell_vwap):
    """原三組賣價探針: d+1 賣出均價不同 → d 的委託逐字相同"""
    md = make_md(T=4); sc = scores_for(md)
    st = LedgerState(shares={c: 40000 for c in md.codes[:22]}, cash=1e6)
    ref = decide(build_asof_snapshot(md, 1, sc, "x"), st, cfg()).sha256
    md.vwap[2, :] = sell_vwap
    assert decide(build_asof_snapshot(md, 1, sc, "x"), st, cfg()).sha256 == ref


def test_tie_break_stable_by_ticker_and_column_shuffle():
    md = make_md(T=4, n=40); sc = np.zeros((md.T, 40)); sc[:, :10] = 1.0         # 大量同值
    md.mcap[:] = 1e5                                                             # 傾斜權重完全同值
    a = decide(build_asof_snapshot(md, 1, sc, "x"), LedgerState(), cfg())
    perm = np.random.default_rng(3).permutation(40); perm = perm[perm != 0]; perm = np.r_[0, perm]
    m2 = copy.deepcopy(md)
    for f in ("close", "vwap", "halt", "mcap", "eligible", "next_ref", "next_up", "next_dn", "ca_cash", "ca_ratio", "ca_unclassified"):
        setattr(m2, f, getattr(md, f)[:, perm])
    m2.codes = [md.codes[k] for k in perm]; m2.__post_init__()
    b = decide(build_asof_snapshot(m2, 1, sc[:, perm], "x"), LedgerState(), cfg())
    assert a.canonical_json == b.canonical_json
    picked = sorted(o["ticker"] for o in a.orders)
    assert picked == sorted(picked)  # orders 依代號排序輸出


# ---------------------------------------------------------------- 官方公式/整張/零股
def test_official_formula_and_whole_lots():
    md = make_md(T=3, price=123.4); sc = scores_for(md)
    fo = decide(build_asof_snapshot(md, 0, sc, "x"), LedgerState(), cfg())
    for o in fo.orders:
        assert o["shares"] % LOT == 0 and o["side"] == "BUY"
        assert o["shares"] == math.floor(o["target_weight"] * 1e9 / 123.4 / 1000 + 1e-9) * 1000


def test_odd_lot_never_ordered_and_residual_kept():
    md = make_md(T=3); sc = scores_for(md)
    st = LedgerState(shares={**{c: 40000 for c in md.codes[:21]}, md.codes[24]: 1500}, cash=1e6)
    sc[:, 24] = -99                                                              # 讓 1500 股那檔被出清
    fo = decide(build_asof_snapshot(md, 1, sc, "x"), st, cfg())
    o = [x for x in fo.orders if x["ticker"] == md.codes[24]]
    assert o and o[0]["shares"] == 1000 and o[0]["side"] == "SELL"
    new, rec = settle(st, fo, md, 2)
    assert abs(new.shares.get(md.codes[24], 0) - 500) < 1e-9 and rec["odd_lot_positions"] >= 1


def test_no_oversell_and_no_daytrade():
    md = make_md(T=3); st = LedgerState(shares={c: 40000 for c in md.codes[:22]}, cash=1e6)
    fo = FrozenOrders("a", "b", [{"ticker": md.codes[0], "side": "SELL", "shares": 50000, "target_weight": 0, "action": "TRIM"}], {}, {})
    new, rec = settle(st, _freeze(fo), md, 1)
    assert "oversell_rejected" in rec["reasons"] and not rec["valid"] and new.warns == 1 and new.shares == st.shares
    fo2 = decide(build_asof_snapshot(md, 1, scores_for(md), "x"), st, cfg())
    t = [o["ticker"] for o in fo2.orders]; assert len(t) == len(set(t))      # 同股票同日只有一個方向


def test_fees_and_tax():
    md = make_md(T=3); st = LedgerState(shares={c: 10000 for c in md.codes[:22]}, cash=0.0)
    fo = _freeze(FrozenOrders("a", "b", [{"ticker": md.codes[1], "side": "SELL", "shares": 2000, "target_weight": 0, "action": "TRIM"},
                                         {"ticker": md.codes[2], "side": "BUY", "shares": 1000, "target_weight": 0, "action": "ADD"}], {}, {}))
    new, rec = settle(st, fo, md, 1)
    assert abs(new.cash - (200000 * (1 - S) - 100000 * (1 + B))) < 1e-6


# ---------------------------------------------------------------- 2. 失敗成交 / 停牌 / 價格界限
def _rotation_case():
    """持有 22 檔, 現金≈0; 分數讓 1 檔被換出、1 檔新進 → 買單依賴賣單所得"""
    md = make_md(T=4, n=30); sc = np.tile(np.arange(30, 0, -1, dtype=float), (4, 1))
    sc[:, 5] = -100                                                      # 持有中第 6 檔分數掉到最後 → 出清
    st = LedgerState(shares={c: 40000 for c in md.codes[:22]}, cash=10000.0)
    return md, sc, st


def test_sell_fails_buy_fills_naive_budget_can_go_negative():
    md, sc, st = _rotation_case()
    fo = decide(build_asof_snapshot(md, 1, sc, "x"), st, cfg(robust_sell_failures=0))
    sold = [o["ticker"] for o in fo.orders if o["side"] == "SELL"]; assert sold
    md.vwap[2, [md.codes.index(c) for c in sold]] = np.nan                # 隔日賣單股票無均價
    new, rec = settle(st, fo, md, 2, fill_policy="no_vwap_no_fill")
    assert rec["unfilled"] >= 1 and "neg_cash" in rec["reasons"] and not rec["valid"]      # 風險被重現: 無效日 + 警告
    assert new.warns == 1


def test_sell_fails_buy_fills_robust_budget_safe():
    md, sc, st = _rotation_case()
    fo = decide(build_asof_snapshot(md, 1, sc, "x"), st, cfg(robust_sell_failures=-1))
    sold = [o["ticker"] for o in fo.orders if o["side"] == "SELL"]
    md.vwap[2, [md.codes.index(c) for c in sold]] = np.nan
    new, rec = settle(st, fo, md, 2, fill_policy="no_vwap_no_fill")
    assert "neg_cash" not in rec["reasons"]


def test_halted_today_no_order_and_missing_bounds_no_order():
    md = make_md(T=3); sc = scores_for(md)
    md.halt[0, 3] = True; md.next_up[0, 4] = np.nan; md.next_dn[0, 4] = np.nan; md.next_ref[0, 4] = np.nan
    md.close[0, 4] = np.nan; md.__post_init__()
    fo = decide(build_asof_snapshot(md, 0, sc, "x"), LedgerState(), cfg())
    assert md.codes[3] not in [o["ticker"] for o in fo.orders] and md.codes[4] not in [o["ticker"] for o in fo.orders]


def test_tick_and_limit_prices():
    up, dn = limit_prices_from_ref(np.array([36.55, 9.99, 101.0, 505.0]))
    assert np.allclose(up, [40.2, 10.95, 111.0, 555.0]) and np.allclose(dn, [32.9, 9.0, 90.9, 454.5])
    assert tick_size(np.array([5, 20, 60, 200, 700, 1500])).tolist() == [0.01, 0.05, 0.1, 0.5, 1.0, 5.0]


def test_budget_uses_limit_up_bound():
    md = make_md(T=3); sc = scores_for(md)
    fo = decide(build_asof_snapshot(md, 0, sc, "x"), LedgerState(), cfg())
    spend = sum(o["shares"] * 110.0 * (1 + B) for o in fo.orders if o["side"] == "BUY")
    assert spend <= 1e9 + 1e-3
    md.vwap[1, :] = 110.0                                                 # 全部漲停價成交 → 現金仍 ≥0
    new, rec = settle(LedgerState(), fo, md, 1)
    assert new.cash >= 0 or "neg_cash" not in rec["reasons"]


# ---------------------------------------------------------------- 4. 邊界
def test_first_day_build_valid_and_counts():
    md = make_md(T=3); fo = decide(build_asof_snapshot(md, 0, scores_for(md), "x"), LedgerState(), cfg())
    new, rec = settle(LedgerState(), fo, md, 1)
    assert rec["valid"] and 20 <= rec["n"] <= 30 and rec["cash_ratio"] < 0.25


def test_cash_25_boundary_and_n_boundary():
    md = make_md(T=3)
    st = LedgerState(shares={c: 30000 for c in md.codes[:20]}, cash=0.0)
    nav = 20 * 30000 * 100.0
    st.cash = nav / 3                                                     # cash/NAV = 0.25 → 違規 (須 <25%)
    new, rec = settle(st, None, md, 1); assert "cash_ge25" in rec["reasons"]
    st2 = LedgerState(shares={c: 30000 for c in md.codes[:19]}, cash=1e5)
    _, rec2 = settle(st2, None, md, 1); assert "n_holdings=19" in rec2["reasons"]
    st3 = LedgerState(shares={c: 30000 for c in md.codes[:20]}, cash=1e5)
    _, rec3 = settle(st3, None, md, 1); assert rec3["valid"]


def test_weight_denominator_falls_together():
    """其他股票同時下跌 → 未加碼的股票權重被動超過 10%: 屬價格超限, 當日不警告"""
    md = make_md(T=4); md.close[1:, 1:] = 50.0; md.vwap[1:, 1:] = 50.0; md.close[1:, 0] = 100.0; md.__post_init__()
    st = LedgerState(shares={c: 20000 for c in md.codes[:20]}, cash=1e5)
    _, rec = settle(st, None, md, 1)
    assert rec["valid"] and rec["w2330"] > 0.09


# ---------------------------------------------------------------- 5. 超限寬限
def test_cap_px_day5_ok_day6_warn_and_reset():
    md = make_md(T=10); md.close[1:, 1] = 300.0; md.__post_init__()
    st = LedgerState(shares={c: 20000 for c in md.codes[:20]}, cash=1e5)   # 1101 漲 3 倍 → ~25% 權重
    recs = []
    for i1 in range(1, 8):
        st, r = settle(st, None, md, i1); recs.append(r)
    assert all(r["valid"] for r in recs[:5]) and "cap_px_day6" in recs[5]["reasons"]
    md2 = make_md(T=10); md2.close[1:4, 1] = 300.0; md2.close[4, 1] = 100.0; md2.close[5:, 1] = 300.0; md2.__post_init__()
    st = LedgerState(shares={c: 20000 for c in md2.codes[:20]}, cash=1e5); rs = []
    for i1 in range(1, 10):
        st, r = settle(st, None, md2, i1); rs.append(r)
    assert all(r["valid"] for r in rs[:9])                             # 回落後重新計時 (assumption Q9)


def test_cap_by_buy_immediate():
    md = make_md(T=3); st = LedgerState(shares={c: 20000 for c in md.codes[:20]}, cash=1e7)
    fo = _freeze(FrozenOrders("a", "b", [{"ticker": md.codes[1], "side": "BUY", "shares": 30000, "target_weight": 0.12, "action": "ADD"}], {}, {}))
    new, rec = settle(st, fo, md, 1); assert "cap_by_buy" in rec["reasons"] and new.warns == 1


# ---------------------------------------------------------------- 6. 無效日 / 取消資格 / 股利
def test_invalid_day_revert_fees_and_ca_once():
    md = make_md(T=3); md.ca_cash[1, 2] = 3.0
    st = LedgerState(shares={c: 20000 for c in md.codes[:20]}, cash=1e5)
    fo = _freeze(FrozenOrders("a", "b", [{"ticker": md.codes[25 - 1], "side": "BUY", "shares": 1000000, "target_weight": 0.1, "action": "BUY"}], {}, {}))
    new, rec = settle(st, fo, md, 1)
    assert not rec["valid"] and rec["cost"] == 0 and new.cash == st.cash and new.shares == st.shares
    assert abs(new.pot_dividend - 20000 * 3.0) < 1e-9                     # 公司行動照常、只一次


def test_third_warning_dq_stops():
    md = make_md(T=8); sc = scores_for(md)
    bad = cfg(cash_target=0.5)                                           # 只投入 50% → 每天現金 ≥25% 違規
    out, _, st = simulate(md, sc, md.dates[0], md.dates[-1], bad)
    assert st.disqualified and len(out) == 3 and out.warns.iloc[-1] == 3
    out2, _, _ = simulate(md, sc, md.dates[0], md.dates[-1], bad, stop_on_dq=False)
    assert out2.post_dq.sum() >= 1


def test_dividend_official_added_once_at_end():
    md = make_md(T=5); md.ca_cash[2, :] = 2.0; sc = scores_for(md)
    out, _, st = simulate(md, sc, md.dates[0], md.dates[-1], cfg(), dividend_mode="official")
    held_at_ex = out.iloc[1]
    assert st.pot_dividend > 0 and abs(out.nav_plus_pot.iloc[-1] - out.nav.iloc[-1] - st.pot_dividend) < 1e-6
    out_r, _, st_r = simulate(md, sc, md.dates[0], md.dates[-1], cfg(), dividend_mode="research_total_return")
    assert st_r.pot_dividend == 0


# ---------------------------------------------------------------- 7. 停牌估值 / NaN
def test_halt_valuation_flagged_both_modes():
    """DataPack §2.5: 查無收盤價 → nav_tradable 以 0 計 (官方); 研究模式用最近收盤; 兩者都計 stale, NaN 不被靜默吞掉"""
    md = make_md(T=3); md.close[1, 1] = np.nan; md.vwap[1, 1] = np.nan; md.__post_init__()
    st = LedgerState(shares={c: 20000 for c in md.codes[:20]}, cash=1e5)
    _, r_off = settle(st, None, md, 1, dividend_mode="official")
    _, r_res = settle(st, None, md, 1, dividend_mode="research_total_return")
    assert r_off["stale_valuations"] == 1 and abs(r_off["nav"] - (19 * 20000 * 100 + 1e5)) < 1e-6
    assert r_res["stale_valuations"] == 1 and abs(r_res["nav"] - (20 * 20000 * 100 + 1e5)) < 1e-6


def test_stock_dividend_becomes_receivable_official():
    """DataPack §2.5: 配股 → receivable_shares, 不計檔數/權重/nav_tradable, 計入 aum (nav_plus_pot)"""
    md = make_md(T=3); md.ca_ratio[1, 1] = 1.1
    st = LedgerState(shares={c: 20000 for c in md.codes[:20]}, cash=1e5)
    new, rec = settle(st, None, md, 1, dividend_mode="official")
    assert new.shares[md.codes[1]] == 20000 and abs(new.receivable_shares[md.codes[1]] - 2000) < 1e-9
    assert rec["odd_lot_positions"] == 0 and abs(rec["nav_plus_pot"] - rec["nav"] - 2000 * 100) < 1e-6
    new2, _ = settle(st, None, md, 1, dividend_mode="research_total_return")
    assert abs(new2.shares[md.codes[1]] - 22000) < 1e-9


def test_no_vwap_excludes_only_that_order():
    """DataPack §2.3 excluded_codes: 缺當日成交均價只排除該檔, 其餘照常成交"""
    md = make_md(T=3); md.vwap[1, 25] = np.nan
    st = LedgerState(shares={c: 20000 for c in md.codes[:21]}, cash=5e6)
    fo = _freeze(FrozenOrders("a", "b", [{"ticker": md.codes[25], "side": "BUY", "shares": 1000, "target_weight": 0, "action": "BUY"},
                                         {"ticker": md.codes[26], "side": "BUY", "shares": 1000, "target_weight": 0, "action": "BUY"}], {}, {}))
    new, rec = settle(st, fo, md, 1)
    assert rec["unfilled"] == 1 and md.codes[26] in new.shares and md.codes[25] not in new.shares and rec["valid"]


# ---------------------------------------------------------------- 8. 手算帳本
def test_hand_ledger():
    md = make_md(T=3, n=21); md.vwap[1, :] = 101.0; md.close[1, :] = 102.0; md.__post_init__()
    st = LedgerState(shares={}, cash=1e9)
    orders = [{"ticker": c, "side": "BUY", "shares": 400000 if c == "2330" else 450000, "target_weight": 0, "action": "BUY"} for c in md.codes]
    new, rec = settle(st, _freeze(FrozenOrders("a", "b", orders, {}, {})), md, 1)
    # 手算: 買進金額 = (400000 + 20×450000) × 101 = 949,400,000; 手續費 ×0.001425 = 1,352,895
    assert abs(new.cash - (1e9 - 949_400_000 - 1_352_895)) < 0.01
    assert abs(rec["nav"] - (new.cash + 9_400_000 * 102.0)) < 0.01 and rec["valid"]


# ---------------------------------------------------------------- 缺分數
def test_missing_scores_no_all_cash():
    md = make_md(T=4); sc = np.full((4, 40), np.nan)
    out, _, _ = simulate(md, sc, md.dates[0], md.dates[-1], cfg())
    assert (out.cash_ratio < 0.25).all() and (out.n >= 20).all() and (out.fallback != "").all()


def test_posture_declared_consistent():
    md = make_md(T=3); fo = decide(build_asof_snapshot(md, 0, scores_for(md), "x"), LedgerState(), cfg())
    assert fo.evidence["posture"] == "increase" and 0 <= fo.evidence["est_cash_ratio"] < 0.25

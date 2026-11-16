"""
事件層 overlay 的引擎接點 (合成市場; 計畫步驟 1 的 E1–E6)。
overlay 只能: 刪掉受限股票的買進/加碼、把指定股票賣到指定整張數、把排除的股票移出目標 (F4 下一名補位)。
overlay=None 或全空 → 與原 F4 委託逐字相同 (真實資料版見 test_regression_hashes.py)。
"""
import os, sys
import numpy as np
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV); sys.path.insert(0, os.path.join(RV, "tests"))
from src.engine.snapshot import build_asof_snapshot
from src.engine.decide import decide, LedgerState, Overlay, candidate_order, target_weights, LOT
from test_engine import make_md, scores_for, cfg


def _snap(seed=3):
    md = make_md(T=3)
    return build_asof_snapshot(md, 1, scores_for(md, seed), "x")


def _state(sn, shares):
    px = {c: sn.close[k] for k, c in enumerate(sn.codes)}
    return LedgerState(shares=dict(shares), cash=1e9 - sum(q * px[c] for c, q in shares.items()))


def _built(sn):
    """首日 F4 建倉後的持股"""
    return {o["ticker"]: o["shares"] for o in decide(sn, LedgerState(), cfg()).orders}


def _steady(sn):
    """剛好落在 F4 目標權重的持股 (現金約 2%) → 純 F4 幾乎不交易"""
    tw, _ = target_weights(sn, [], cfg())
    return {sn.codes[j]: int(w * 1e9 / sn.close[j] // LOT * LOT) for j, w in tw.items()}


def _by(fo):
    return {o["ticker"]: o for o in fo.orders}


def _after(st, fo):
    out = dict(st.shares)
    for o in fo.orders: out[o["ticker"]] = out.get(o["ticker"], 0) + (o["shares"] if o["side"] == "BUY" else -o["shares"])
    return out


# ---------------------------------------------------------------- E1
def test_overlay_none_or_empty_is_identical():
    sn = _snap()
    for st in (LedgerState(), _state(sn, _built(sn))):
        a = decide(sn, st, cfg()).sha256
        assert decide(sn, st, cfg(), overlay=None).sha256 == a == decide(sn, st, cfg(), overlay=Overlay()).sha256
    tw, _ = target_weights(sn, [], cfg())
    assert set(sn.codes[j] for j in tw) == set(candidate_order(sn, cfg())[:22])


# ---------------------------------------------------------------- E2
def test_no_add_blocks_new_buy_and_next_rank_backfills():
    sn = _snap(); order = candidate_order(sn, cfg())
    base = decide(sn, LedgerState(), cfg())
    fo = decide(sn, LedgerState(), cfg(), overlay=Overlay(no_add=frozenset([order[0]])))
    bought = {o["ticker"] for o in fo.orders if o["side"] == "BUY"}
    assert order[0] in _by(base) and order[0] not in bought and order[22] in bought
    assert len(fo.orders) == len(base.orders) and not any(o["side"] == "SELL" for o in fo.orders)


# ---------------------------------------------------------------- E3
def test_no_add_blocks_rebalance_add_without_selling():
    sn = _snap(); held = _built(sn)
    big = max(held, key=lambda c: held[c] * sn.close[sn.codes.index(c)])
    held[big] = held[big] // 2 // LOT * LOT                          # 低配 > 2 個百分點 → F4 會加碼
    st = _state(sn, held)
    assert _by(decide(sn, st, cfg()))[big]["side"] == "BUY"
    assert big not in _by(decide(sn, st, cfg(), overlay=Overlay(no_add=frozenset([big]))))


def test_no_add_blocks_cash_topup_add_without_selling():
    sn = _snap(); held = {c: q - max(LOT, q // 12 // LOT * LOT) for c, q in _built(sn).items()}   # 每檔小幅低配, 現金 > 5% → 現金補足
    st = _state(sn, held)
    base = _by(decide(sn, st, cfg()))
    c = sorted(t for t, o in base.items() if o["side"] == "BUY")[0]
    fo = _by(decide(sn, st, cfg(), overlay=Overlay(no_add=frozenset([c]))))
    assert c not in fo and any(o["side"] == "BUY" for o in fo.values())


# ---------------------------------------------------------------- E4
def test_force_shares_sells_exactly_and_never_adds():
    sn = _snap(); held = _built(sn)
    c = max(held, key=held.get); f = held[c] // 2 // LOT * LOT
    st = _state(sn, held)
    o = _by(decide(sn, st, cfg(), overlay=Overlay(no_add=frozenset([c]), force_shares=((c, f),))))[c]
    assert o["side"] == "SELL" and o["shares"] == held[c] - f
    held[c] = held[c] // 2 // LOT * LOT; st = _state(sn, held)       # F4 想加碼; force ≥ 整張持股 → 不買也不賣
    assert _by(decide(sn, st, cfg()))[c]["side"] == "BUY"
    assert c not in _by(decide(sn, st, cfg(), overlay=Overlay(force_shares=((c, held[c] + 5 * LOT),))))


# ---------------------------------------------------------------- E5
def test_exclude_with_partial_force_and_backfill():
    sn = _snap(); held = _steady(sn); order = candidate_order(sn, cfg()); st = _state(sn, held)
    c = sorted(t for t in held if t not in _by(decide(sn, st, cfg())))[0]   # 純 F4 不動它
    f = held[c] // 2 // LOT * LOT
    fo = _by(decide(sn, st, cfg(), overlay=Overlay(exclude=frozenset([c]), force_shares=((c, f),))))
    assert fo[c]["side"] == "SELL" and fo[c]["shares"] == held[c] - f
    new = [t for t, o in fo.items() if o["side"] == "BUY" and t not in held]
    assert new and all(t in order[:23] for t in new)                    # 空位由 F4 下一名補
    full = _by(decide(sn, st, cfg(), overlay=Overlay(exclude=frozenset([c]))))
    assert full[c]["side"] == "SELL" and full[c]["shares"] == held[c]


# ---------------------------------------------------------------- E6
def test_random_overlays_only_remove_buys_and_hit_forced_shares():
    for seed in range(300):
        rng = np.random.default_rng(seed)
        sn = _snap(seed=seed % 7 + 1); built = _built(sn)
        held = {c: max(0, q + int(rng.integers(-3, 4)) * LOT) for c, q in built.items()}
        held = {c: q for c, q in held.items() if q > 0}
        st = _state(sn, held); hk = sorted(held)
        no_add = frozenset(rng.choice(sn.codes, size=int(rng.integers(0, 6)), replace=False))
        exclude = frozenset(rng.choice(hk, size=int(rng.integers(0, 4)), replace=False))
        fc = rng.choice(hk, size=int(rng.integers(0, 4)), replace=False)
        force = tuple((str(c), int(rng.integers(0, held[c] // LOT + 3)) * LOT) for c in fc)
        fo = decide(sn, st, cfg(), overlay=Overlay(no_add=no_add, exclude=exclude, force_shares=force))
        after = _after(st, fo)
        for o in fo.orders:
            assert not (o["side"] == "BUY" and o["ticker"] in no_add | exclude), (seed, o)
        for c, f in force:
            assert after[c] == min(f, held[c]), (seed, c, f, held[c], after[c])


# ---------------------------------------------------------------- E7 (10/24 稽核 A1)
def test_forced_shares_exact_with_non_round_nav():
    """E6 的淨值剛好 10 億、收盤是整數, 抓不到: 賽中淨值有零頭, 權重 round 到 8 位後 floor 可能少 1 張 (多賣)"""
    bad = []
    for seed in range(300):
        rng = np.random.default_rng(seed)
        md = make_md(T=3, close=np.round(rng.uniform(8, 600, (3, 40)), 2))
        sn = build_asof_snapshot(md, 1, scores_for(md, seed), "x"); held = _built(sn)
        st = LedgerState(shares=held, cash=float(rng.uniform(0, 1e8)))
        for c in rng.choice(sorted(held), size=3, replace=False):
            f = int(rng.integers(0, held[c] // LOT)) * LOT
            got = _after(st, decide(sn, st, cfg(), overlay=Overlay(force_shares=((str(c), f),))))[str(c)]
            if got != f: bad.append((seed, str(c), f, got))
    assert not bad, bad[:5]

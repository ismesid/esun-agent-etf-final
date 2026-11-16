"""
事件層持久限制 (計畫步驟 3, R1–R11): 跨日不買回、部分出場分天續賣、到期、上限、以送件紀錄為準。
股數全由 restrict.plan_day 依規則算 (AI 只決定代號與動作類別)。合成市場 + 真實交易日曆。
"""
import json, os, sys
import numpy as np, pandas as pd, pytest
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV); sys.path.insert(0, os.path.join(RV, "tests"))
from src.engine.snapshot import build_asof_snapshot
from src.engine.decide import decide, LedgerState, target_weights, LOT
from src.events import restrict as RS
from src.live import daily as D, reconcile as RC
from test_engine import make_md, scores_for, cfg

TD = D.trading_days()
RCFG = dict(days=10, max_active=5, start="2026-10-27", daily_event_sell_cap_nav=0.10, reduce_max_fraction=0.5)


def _snap(i=1, seed=3, T=6, big2330=False):
    mcap = None
    if big2330:                                                  # 2330 市值放大 → 權重頂到 23.5% 上限
        mcap = np.linspace(2, 1, 40)[None, :] * np.ones((T, 1)) * 1e5; mcap[:, 0] *= 40
    md = make_md(T=T, mcap=mcap)
    return build_asof_snapshot(md, i, scores_for(md, seed), "x")


def _steady(sn):
    tw, _ = target_weights(sn, [], cfg())
    sh = {sn.codes[j]: int(w * 1e9 / sn.close[j] // LOT * LOT) for j, w in tw.items()}
    return LedgerState(shares=sh, cash=1e9 - sum(q * sn.close[sn.codes.index(c)] for c, q in sh.items()))


def _after(st, fo):
    out = dict(st.shares)
    for o in fo.orders: out[o["ticker"]] = out.get(o["ticker"], 0) + (o["shares"] if o["side"] == "BUY" else -o["shares"])
    return out


def _settle(st, fo, sn):
    px = {c: sn.close[k] for k, c in enumerate(sn.codes)}
    sh = {c: q for c, q in _after(st, fo).items() if q > 0}
    cash = st.cash - sum((o["shares"] if o["side"] == "BUY" else -o["shares"]) * px[o["ticker"]] for o in fo.orders)
    return LedgerState(shares=sh, cash=cash)


def _day(sn, st, restr):
    """一天: 純 F4 基線 → 限制計畫 → 引擎 (同 overlay 的實際流程)"""
    fo0 = decide(sn, st, cfg())
    up = {c: float(sn.up[k]) for k, c in enumerate(sn.codes)}
    nav = st.cash + sum(q * sn.close[sn.codes.index(c)] for c, q in st.shares.items())
    ov, plan = RS.plan_day(restr, held=st.shares, base_after=_after(st, fo0), up=up, nav=nav, cfg=RCFG)
    return decide(sn, st, cfg(), overlay=ov), plan, nav, up


def _r(t, kind, set_on="2026-10-27", target=None, **kw):
    r = dict(ticker=t, kind=kind, set_on=set_on, expires_on=RS.expiry(set_on, TD, RCFG["days"]), event_id=f"{t}:E1", card_id="C1",
             origin="A" if kind == "NO_ADD" else "B", target_shares=target, facts=[], persist=True)
    r.update(kw); return r


# ---------------------------------------------------------------- R1 / R2 / R3: 跨日
def test_R1_exit_next_day_no_rebuy_and_keeps_selling():
    sn = _snap(); st = _steady(sn); c = sorted(st.shares)[3]
    r = _r(c, "EXIT", target=0)
    for _ in range(3):
        fo, plan, *_ = _day(sn, st, [r])
        assert not any(o["ticker"] == c and o["side"] == "BUY" for o in fo.orders)
        st = _settle(st, fo, sn)
    assert st.shares.get(c, 0) == 0


def test_R2_reduce_cap_blocks_topup_next_day():
    sn = _snap(); st = _steady(sn); c = sorted(st.shares)[3]
    cap = st.shares[c] // 2 // LOT * LOT
    r = _r(c, "CAP", target=cap)
    fo, plan, *_ = _day(sn, st, [r]); st = _settle(st, fo, sn)
    assert st.shares[c] == cap
    st = LedgerState(shares=dict(st.shares), cash=st.cash + 0.08e9)        # 現金 > 5% → 純 F4 會補低配
    assert any(o["ticker"] == c and o["side"] == "BUY" for o in decide(sn, st, cfg()).orders)
    fo, plan, *_ = _day(sn, st, [r])
    assert not any(o["ticker"] == c for o in fo.orders)


def test_R3_large_exit_spreads_over_days_within_cap():
    sn = _snap(big2330=True); st = _steady(sn)
    w = st.shares["2330"] * sn.close[0] / 1e9
    assert w > 0.2                                                           # 2330 約 23% 淨值
    r = _r("2330", "EXIT", target=0); days = 0
    while st.shares.get("2330", 0) > 0:
        fo, plan, nav, up = _day(sn, st, [r]); days += 1
        sold = sum(o["shares"] for o in fo.orders if o["ticker"] == "2330" and o["side"] == "SELL")
        assert sold * up["2330"] <= 0.10 * nav + 1e-6 and sold > 0
        assert not any(o["ticker"] == "2330" and o["side"] == "BUY" for o in fo.orders)
        st = _settle(st, fo, sn)
        assert days <= 4
    assert days == 3


# ---------------------------------------------------------------- R4: 到期 (交易日曆)
def test_R4_expiry_counts_trading_days_across_holiday():
    tds = [str(d.date()) for d in TD]
    k = tds.index("2026-10-27")
    assert RS.expiry("2026-10-27", TD, 10) == tds[k + 9]
    assert RS.expiry("2026-10-22", TD, 2) == "2026-10-27"                    # 10/23 颱風休市、10/26 補假不算
    d = [("2026-10-27", dict(mode="enabled", new=[_r("1101", "NO_ADD")], lifted=[]))]
    assert [x["ticker"] for x in RS.fold(d, tds[k + 9], TD, RCFG)] == ["1101"]
    assert RS.fold(d, tds[k + 10], TD, RCFG) == []


# ---------------------------------------------------------------- R5 / R11: 計畫 (純程式)
def test_R11_final_never_above_f4_baseline_random():
    sn = _snap(); st0 = _steady(sn); codes = sorted(st0.shares)
    for seed in range(200):
        rng = np.random.default_rng(seed)
        held = {c: max(LOT, q + int(rng.integers(-5, 6)) * LOT) for c, q in st0.shares.items()}
        st = LedgerState(shares=held, cash=float(rng.uniform(0.0, 0.1)) * 1e9)
        rs = []
        for c in rng.choice(codes, size=int(rng.integers(1, 6)), replace=False):
            k = ["NO_ADD", "CAP", "EXIT"][int(rng.integers(0, 3))]
            rs.append(_r(str(c), k, target=None if k == "NO_ADD" else (0 if k == "EXIT" else held[c] // 2 // LOT * LOT)))
        fo0 = decide(sn, st, cfg()); base = _after(st, fo0)
        fo, plan, nav, up = _day(sn, st, rs)
        after = _after(st, fo); used = 0.0
        for r in rs:
            c = r["ticker"]
            assert after.get(c, 0) <= max(base.get(c, 0), held[c]) if r["kind"] == "NO_ADD" else after.get(c, 0) <= min(base.get(c, 0), held[c]), (seed, r)
            assert not any(o["ticker"] == c and o["side"] == "BUY" for o in fo.orders), (seed, r)
            used += plan[c]["event_sell"] * up[c] if c in plan else 0
        assert used <= 0.10 * nav + 1e-6, seed


# ---------------------------------------------------------------- R7 / R8 / R9: 以送件紀錄為準
def _run(root, td, did, delta, status="OK"):
    rd = os.path.join(root, td, did); os.makedirs(os.path.join(rd, "event_overlay"), exist_ok=True)
    if delta is not None:
        json.dump(delta, open(os.path.join(rd, "event_overlay", "restrictions_delta.json"), "w", encoding="utf-8"))
    with open(os.path.join(root, "registry.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(trade_date=td, decision_id=did, status=status, run_dir=os.path.relpath(rd, D.RV))) + "\n")


def test_R7_recorded_run_wins_and_unrecorded_day_uses_latest_with_note(tmp_path):
    root = str(tmp_path)
    _run(root, "2026-10-27", "draft", dict(mode="enabled", new=[_r("1101", "NO_ADD")], lifted=[]))
    _run(root, "2026-10-27", "final", dict(mode="enabled", new=[_r("1102", "NO_ADD")], lifted=[]))
    RC.record_submission(root, "2026-10-27", "draft", "x", "2026-10-26T20:00:00+08:00", "confirmed")
    d, notes = RS.load_deltas(root, "2026-10-28", RCFG)
    assert [x["ticker"] for x in RS.fold(d, "2026-10-28", TD, RCFG)] == ["1101"] and not notes
    _run(root, "2026-10-28", "only", dict(mode="enabled", new=[_r("1103", "NO_ADD", set_on="2026-10-28")], lifted=[]))
    d, notes = RS.load_deltas(root, "2026-10-29", RCFG)
    assert sorted(x["ticker"] for x in RS.fold(d, "2026-10-29", TD, RCFG)) == ["1101", "1103"] and any("2026-10-28" in n for n in notes)


def test_R8_shadow_and_pre_start_runs_add_nothing(tmp_path):
    root = str(tmp_path)
    _run(root, "2026-10-23", "rehearsal", dict(mode="enabled", new=[_r("1101", "NO_ADD", set_on="2026-10-23")], lifted=[]))
    _run(root, "2026-10-27", "sh", dict(mode="shadow", new=[_r("1102", "NO_ADD")], lifted=[]))
    d, _ = RS.load_deltas(root, "2026-10-28", RCFG)
    assert RS.fold(d, "2026-10-28", TD, RCFG) == []


def test_R9_rerun_same_day_last_record_only_no_duplicates(tmp_path):
    root = str(tmp_path)
    for did in ("a", "b"):
        _run(root, "2026-10-27", did, dict(mode="enabled", new=[_r("1101", "NO_ADD")], lifted=[]))
        RC.record_submission(root, "2026-10-27", did, "x", "2026-10-26T20:00:00+08:00", "confirmed")
    d, _ = RS.load_deltas(root, "2026-10-28", RCFG)
    assert [x["ticker"] for x in RS.fold(d, "2026-10-28", TD, RCFG)] == ["1101"]


def test_closure_day_and_not_received_submissions_add_nothing(tmp_path, monkeypatch):
    """10/25 紙上演練 A2: 送出後才公告休市的日子 (平台作廢) 與平台沒收到的送出 → 該日限制都不算"""
    root = str(tmp_path); real = D.closures
    _run(root, "2026-10-27", "a", dict(mode="enabled", new=[_r("1101", "NO_ADD")], lifted=[]))
    RC.record_submission(root, "2026-10-27", "a", "x", "2026-10-26T20:00:00+08:00", "unknown")
    RC.resolve_unknown(root, "2026-10-27", received=False)
    _run(root, "2026-10-28", "b", dict(mode="enabled", new=[_r("1102", "NO_ADD", set_on="2026-10-28")], lifted=[]))
    RC.record_submission(root, "2026-10-28", "b", "x", "2026-10-27T20:00:00+08:00", "confirmed")
    monkeypatch.setattr(D, "closures", lambda: real() | {"2026-10-28"})
    d, notes = RS.load_deltas(root, "2026-10-29", RCFG)
    assert RS.fold(d, "2026-10-29", D.trading_days(), RCFG) == [] and any("休市" in n for n in notes)


@pytest.mark.parametrize("junk", ["\n", "﻿", '{"trade_date": "2026-10-2'])
def test_corrupt_jsonl_lines_skipped_with_note(tmp_path, junk):
    """10/24 稽核 B3: registry / submissions 有空行、BOM、寫到一半的行 → 不崩潰; 壞行略過並在註記提醒"""
    root = str(tmp_path)
    _run(root, "2026-10-27", "a", dict(mode="enabled", new=[_r("1101", "NO_ADD")], lifted=[]))
    RC.record_submission(root, "2026-10-27", "a", "x", "2026-10-26T20:00:00+08:00", "confirmed")
    for f in ("registry.jsonl", "submissions.jsonl"):
        raw = open(os.path.join(root, f), encoding="utf-8").read()
        open(os.path.join(root, f), "w", encoding="utf-8").write(junk + raw if junk == "﻿" else raw + junk)
    d, notes = RS.load_deltas(root, "2026-10-28", RCFG)
    assert [x["ticker"] for x in RS.fold(d, "2026-10-28", TD, RCFG)] == ["1101"]
    assert len(RC.read_submissions(root)) == 1
    assert bool([n for n in notes if "無法解析" in n]) == junk.startswith("{")


def test_new_restriction_targets_sell_at_most_half():
    mk = lambda k, sh: RS.new_restriction(dict(ticker="1101", card_id="C1", event_id="1101:E1"), k, trade_date="2026-10-27", TD=TD, cfg=RCFG,
                                          held={"1101": sh}, facts=[])["target_shares"]
    assert (mk("CAP", 5000), mk("CAP", 10000), mk("CAP", 10500), mk("EXIT", 5000), mk("NO_ADD", 5000)) == (3000, 5000, 5000, 0, None)


def test_lift_and_escalation_in_fold():
    d = [("2026-10-27", dict(mode="enabled", new=[_r("1101", "NO_ADD"), _r("1102", "CAP", target=5000)], lifted=[])),
         ("2026-10-28", dict(mode="enabled", new=[_r("1102", "EXIT", set_on="2026-10-28", target=0, event_id="1102:E9")], lifted=["1101"]))]
    act = RS.fold(d, "2026-10-29", TD, RCFG)
    assert [(x["ticker"], x["kind"]) for x in act] == [("1102", "EXIT")]

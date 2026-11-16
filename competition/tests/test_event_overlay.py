"""
事件層接合 run_overlay (合成市場; 計畫步驟 4 的 F1、F4 與步驟 7 的 X1–X4)。
D-Plan 以極簡假文件代替 (真實 D-Plan 與 9 項自檢見 test_events_e2e.py)。不呼叫真實 API。
"""
import json, os, sys
import numpy as np, pandas as pd
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV); sys.path.insert(0, os.path.join(RV, "tests"))
from src.engine.snapshot import build_asof_snapshot
from src.engine.decide import decide, LedgerState, target_weights, candidate_order, LOT
from src.events import overlay as EO, restrict as RS, config as EC
from src.live import daily as D
from test_engine import make_md, scores_for, cfg

TD = D.trading_days(); T = "2026-10-28"
CUT = "2026-10-27T20:00:00+08:00"; WS = "2026-10-26T13:30:00+08:00"


def _setup(seed=3):
    md = make_md(T=3); sn = build_asof_snapshot(md, 1, scores_for(md, seed), "x")
    tw, _ = target_weights(sn, [], cfg())
    sh = {sn.codes[j]: int(w * 1e9 / sn.close[j] // LOT * LOT) for j, w in tw.items()}
    sh[sorted(sh)[0]] //= 2 * LOT; sh[sorted(sh)[0]] *= LOT                    # 一檔低配 → 純 F4 會加碼
    for c in sorted(sh)[-3:]: sh.pop(c)                                         # 三檔目標股未持有 → 純 F4 會新建倉
    st = LedgerState(shares=sh, cash=1e9 - sum(q * sn.close[sn.codes.index(c)] for c, q in sh.items()))
    up = {c: float(sn.up[k]) for k, c in enumerate(sn.codes)}; close = {c: float(sn.close[k]) for k, c in enumerate(sn.codes)}
    nav = st.cash + sum(q * close[c] for c, q in st.shares.items())
    return sn, st, decide(sn, st, cfg()), up, close, nav


def mini_doc(fo, st):
    decs = [dict(decision_id=f"D{k + 1}", ticker=o["ticker"], inference_refs=[f"I{k + 2}"]) for k, o in enumerate(fo.orders)]
    infs = [dict(inf_id="I1", premise_refs=["O1"], logic="hold" * 5)] + [dict(inf_id=f"I{k + 2}", premise_refs=["O1"], logic="rule" * 5) for k in range(len(fo.orders))]
    ntd = [dict(ticker=c, reason_refs=["I1"]) for c, q in sorted(st.shares.items()) if q > 0 and c not in {o["ticker"] for o in fo.orders}]
    return dict(trade_date=T, sources=[dict(source_id="S1")], observations=[dict(obs_id="O1")], inferences=infs, decisions=decs, no_trade_decisions=ntd,
                orders=fo.orders, market_view=dict(logic="mv"), agent_metadata=dict(model_provider="other", model_version="rule"))


def _doc(sid, code, text, typ="primary_official"):
    return dict(source_id=sid, source_type=typ, publisher="twse_material" if typ == "primary_official" else "鉅亨網", url=f"https://x/{sid}",
                published_at="2026-10-27T15:00:00+08:00", time_precision="second", first_seen_at="2026-10-27T16:00:00+08:00", in_window=True,
                title=text[:30], coverage="full", excerpt=text, _code=code)


def _pack(docs, codes):
    comp = [dict(code=c, name=f"N{c}", coverage="NEW_EVENTS", documents=[{k: v for k, v in d.items() if k != "_code"} for d in docs if d["_code"] == c]) for c in codes]
    return dict(trade_date=T, cutoff=CUT, window_start=WS, companies=comp, official_coverage={"twse_material": "OK"},
                doc_index={d["source_id"]: dict(content_hash="h" + d["source_id"]) for d in docs}, pack_hash="p")


def _card(cid, t, sid, quote, act):
    return dict(card_id=cid, ticker=t, event_type="regulatory", event_time="2026-10-27", facts=[dict(source_id=sid, quote=quote, claim=quote)],
                interpretation="影響營運與獲利", novelty="新公告", expectation_comparison="unknown", counter_evidence="金額未定", alternative_explanations="",
                unconfirmed="", within_season=True, horizon_note="", invalidation_conditions="", recheck_by=T, proposed_action=act,
                rationale_vs_f4="事件風险", evidence_strength="strong", impact_uncertainty="high")


QT = "主管機關對本公司展開調查並處以罰鍰, 公司證實收到函文"


def _research(sn, st, fo0, *, A=(), B=(), extra=None):
    codes = candidate_order(sn, cfg())[:40] + sorted(st.shares)
    codes = sorted(set(codes)); docs, cards = [], []
    for k, t in enumerate(list(A) + [b for b, _ in B]):
        docs.append(_doc(f"E{k}", t, f"{t} 公告: {QT}。")); cards.append(_card(f"C{k}", t, f"E{k}", QT, "VETO_BUY" if t in A else dict(B)[t]))
    prop = dict(cards=cards, layer_A=[dict(ticker=t, card_id=f"C{k}", reason="x") for k, t in enumerate(A)],
                layer_B=[dict(ticker=t, card_id=f"C{len(A) + k}", action=a, reason="x") for k, (t, a) in enumerate(B)], lift=[], no_change_note="", coverage_notes="")
    if extra: prop.update(extra)
    return dict(ok=True, pack=_pack(docs, codes), proposal=prop, meta=dict(llm=dict(served_model="synthetic")))


def _run(tmp_path, sn, st, fo0, up, close, nav, research, active=(), *, mode="enabled", layers=("A", "B"), check=None, as_ok=None, name="o"):
    return EO.run_overlay(snap=sn, st=st, cfg=cfg(), fo0=fo0, nav=nav, close=close, up=up, trade_date=T, research=research, mode=mode, layers=layers,
                          out_dir=str(tmp_path / name), TD=TD, active=list(active), dplan_builder=lambda f: mini_doc(f, st),
                          self_check=check or (lambda d: [("x", True, "")]), as_check=as_ok or (lambda f: dict(ok=True)), quota_root=str(tmp_path / name / "q"))


def _rs(t, kind, target=None):
    return dict(ticker=t, kind=kind, set_on="2026-10-27", expires_on=RS.expiry("2026-10-27", TD, 10), event_id=f"{t}:E0", card_id="C0", origin="B",
                target_shares=target, facts=[dict(source_id="E0", source_type="primary_official", publisher="twse_material", url="https://x/E0",
                                                   published_at="2026-10-27T15:00:00+08:00", first_seen_at="2026-10-27T16:00:00+08:00", title="t", quote=QT)], persist=True)


# ---------------------------------------------------------------- F1 / F4
def test_F1_research_failure_keeps_restrictions_not_pure_f4(tmp_path):
    sn, st, fo0, up, close, nav = _setup(); c = sorted(st.shares)[3]
    s = _run(tmp_path, sn, st, fo0, up, close, nav, dict(ok=False, error="timeout"), active=[_rs(c, "EXIT", 0)])
    assert s["status"] == "DEGRADED" and s["ai_variant"] == "AI"
    ai, f4 = s["_fos"]["AI"], s["_fos"]["F4"]
    assert ai.sha256 == s["_fos"]["R"].sha256 != f4.sha256
    assert any(o["ticker"] == c and o["side"] == "SELL" for o in ai.orders) and not any(o["ticker"] == c and o["side"] == "BUY" for o in ai.orders)
    delta = json.load(open(tmp_path / "o" / "restrictions_delta.json", encoding="utf-8"))
    assert delta["mode"] == "enabled" and delta["new"] == []


def test_F4_ai_fails_falls_back_to_R_then_pure_f4_then_blocked(tmp_path):
    sn, st, fo0, up, close, nav = _setup(); pend = sorted({o["ticker"] for o in fo0.orders if o["side"] == "BUY"})
    r = _research(sn, st, fo0, A=[pend[0]])
    fail_ai = lambda d: [("x", not any(n["ticker"] == pend[0] for n in d["no_trade_decisions"]), "")]   # 只有 AI 方案會有今日 A 的不交易紀錄
    s = _run(tmp_path, sn, st, fo0, up, close, nav, r, active=[_rs(sorted(st.shares)[3], "NO_ADD")], check=fail_ai, name="a")
    assert s["ai_variant"] == "R" and s["status"] == "DEGRADED"
    assert json.load(open(tmp_path / "a" / "restrictions_delta.json", encoding="utf-8"))["mode"] == "enabled:R"
    s = _run(tmp_path, sn, st, fo0, up, close, nav, r, active=[_rs(sorted(st.shares)[3], "EXIT", 0)], as_ok=lambda f: dict(ok=f.sha256 == fo0.sha256), name="b")
    assert s["ai_variant"] == "F4" and s["status"] == "DEGRADED"                 # 使用者 10/24: R 也不過 → 程式自動退純 F4
    assert json.load(open(tmp_path / "b" / "restrictions_delta.json", encoding="utf-8"))["new"] == []
    s = _run(tmp_path, sn, st, fo0, up, close, nav, r, active=[_rs(sorted(st.shares)[3], "EXIT", 0)], as_ok=lambda f: dict(ok=False), name="c")
    assert s["ai_variant"] is None and s["status"] == "BLOCKED"


def test_accepted_A_and_B_become_next_day_restrictions(tmp_path):
    sn, st, fo0, up, close, nav = _setup(); pend = sorted({o["ticker"] for o in fo0.orders if o["side"] == "BUY" and o["ticker"] not in st.shares})
    held = sorted(st.shares)
    s = _run(tmp_path, sn, st, fo0, up, close, nav, _research(sn, st, fo0, A=pend[:1], B=[(held[4], "EXIT_REVIEW"), (held[5], "REDUCE")]))
    assert s["ai_variant"] == "AI"
    delta = json.load(open(tmp_path / "o" / "restrictions_delta.json", encoding="utf-8"))
    kinds = {r["ticker"]: (r["kind"], r["target_shares"]) for r in delta["new"]}
    whole = st.shares[held[5]] // LOT * LOT
    assert kinds == {pend[0]: ("NO_ADD", None), held[4]: ("EXIT", 0), held[5]: ("CAP", whole - whole // 2 // LOT * LOT)}
    assert RS.fold([("2026-10-28", delta)], "2026-10-29", TD, EC.restrict_cfg()) and all(r["facts"] for r in delta["new"])
    ai = s["_fos"]["AI"]
    assert not any(o["ticker"] == pend[0] for o in ai.orders)


# ---------------------------------------------------------------- X1–X4: AI 不碰量化
def _invariants(s, st, fo0, sn, nav, up):
    ai = s["_fos"]["AI"]; acc = s["accepted"]
    cands = set(candidate_order(sn, cfg())[:40]); pend = {o["ticker"] for o in fo0.orders if o["side"] == "BUY"}
    assert len(acc["A"]) <= 3 and all(a["ticker"] in cands | pend for a in acc["A"])
    assert all(b["ticker"] in st.shares for b in acc["B"]) and not acc["LIFT"]
    base = EO.after_shares(st, fo0); after = EO.after_shares(st, ai)
    restricted = {a["ticker"] for a in acc["A"]} | {b["ticker"] for b in acc["B"]}
    order = candidate_order(sn, cfg())
    extra_sell = 0.0
    for c in set(base) | set(after):
        if after.get(c, 0) > max(base.get(c, 0), st.shares.get(c, 0)):           # 比 F4 多買 → 只能是補位 (排名在前 22 + 被擋檔數內, 未受限)
            assert c not in restricted and order.index(c) < 22 + len(restricted) + 3, c
        if after.get(c, 0) < min(base.get(c, 0), st.shares.get(c, 0)):            # 比 F4 多賣 → 只能是 B 核准的股票
            assert c in {b["ticker"] for b in acc["B"]}, c
            extra_sell += (min(base.get(c, 0), st.shares.get(c, 0)) - after.get(c, 0)) * up[c]
    assert extra_sell <= 0.10 * nav + 1e-6


def test_X1_fuzzed_proposals_stay_in_rule_set(tmp_path):
    sn, st, fo0, up, close, nav = _setup(); codes = list(sn.codes); held = sorted(st.shares); n = dict(A=0, B=0, sell=0)
    for seed in range(150):
        rng = np.random.default_rng(seed)
        pick = lambda pool, n: [str(x) for x in rng.choice(pool, size=n, replace=False)]
        A = pick(codes, int(rng.integers(0, 6))); B = [(t, str(rng.choice(["REDUCE", "EXIT_REVIEW", "HOLD", "SELL_ALL", "BUY"]))) for t in pick(held + ["9999"], int(rng.integers(0, 5)))]
        r = _research(sn, st, fo0, A=A, B=[(t, a) for t, a in B if a in ("REDUCE", "EXIT_REVIEW")])
        p = r["proposal"]
        p["layer_B"] += [dict(ticker=t, card_id="C99", action=a, reason="x", shares=int(rng.integers(1, 10 ** 9))) for t, a in B if a not in ("REDUCE", "EXIT_REVIEW")]
        p["layer_A"] += [dict(ticker=str(rng.choice(["", None, 123, "0000"])), card_id=None)]
        p["lift"] = [dict(ticker=held[0], card_id="C0", reason="x")]
        for c in p["cards"]: c.update(weight=float(rng.uniform(0, 1)), target_shares=int(rng.integers(0, 10 ** 6)))
        s = _run(tmp_path, sn, st, fo0, up, close, nav, r, name=f"f{seed}")
        _invariants(s, st, fo0, sn, nav, up)
        n["A"] += len(s["accepted"]["A"]); n["B"] += len(s["accepted"]["B"]); n["sell"] += sum(p["event_sell"] > 0 for p in s["plan"].values())
    assert n["A"] > 50 and n["B"] > 50 and n["sell"] > 50, n                   # 不是空測: 大量提案真的被核准並產生事件賣出


def test_X2_X3_numeric_fields_and_layer_C_change_nothing(tmp_path):
    sn, st, fo0, up, close, nav = _setup(); pend = sorted({o["ticker"] for o in fo0.orders if o["side"] == "BUY"}); held = sorted(st.shares)
    base = _run(tmp_path, sn, st, fo0, up, close, nav, _research(sn, st, fo0, A=pend[:2], B=[(held[4], "REDUCE")]), name="x0")
    noisy = _research(sn, st, fo0, A=pend[:2], B=[(held[4], "REDUCE")],
                      extra=dict(layer_C=dict(decision="SWAP", swaps=[dict(remove=held[1], add=pend[3])], initial_selection=pend), shares=10 ** 9, weights={held[4]: 0.0}))
    for it in noisy["proposal"]["layer_B"] + noisy["proposal"]["layer_A"]: it.update(shares=1, weight=0.25, price=1.0, reduce_fraction=1.0)
    s = _run(tmp_path, sn, st, fo0, up, close, nav, noisy, name="x1")
    assert s["_fos"]["AI"].sha256 == base["_fos"]["AI"].sha256 != fo0.sha256


def test_X4_offline_rerun_identical(tmp_path):
    sn, st, fo0, up, close, nav = _setup(); pend = sorted({o["ticker"] for o in fo0.orders if o["side"] == "BUY"}); held = sorted(st.shares)
    r = _research(sn, st, fo0, A=pend[:1], B=[(held[4], "EXIT_REVIEW")])
    a = _run(tmp_path, sn, st, fo0, up, close, nav, r, name="r1")["_fos"]["AI"].sha256
    b = _run(tmp_path, sn, st, fo0, up, close, nav, r, name="r2")["_fos"]["AI"].sha256
    assert a == b

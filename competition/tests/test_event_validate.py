"""
驗證器 (第一層 A、第二層 B、LIFT; C 已移除) — 計畫步驟 2/3 的 R5、R6、R10 與 guaisme 第 2、3 節的改寫。
驗證器只判斷證據與權限, 不算股數 (股數見 test_event_restrict.py)。不呼叫真實 API。
"""
import os, sys
import pandas as pd
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.events import validate as V, config as EC

CUT = "2026-10-26T20:00:00+08:00"
WSTART = "2026-10-23T13:30:00+08:00"
CFG = EC.load()


def doc(sid, code, text, *, pub="2026-10-26T15:00:00+08:00", typ="primary_official", seen="2026-10-26T16:00:00+08:00", prec="second"):
    return dict(source_id=sid, source_type=typ, publisher="twse_material" if typ == "primary_official" else "鉅亨網", url=f"https://x/{sid}",
                published_at=pub, time_precision=prec, first_seen_at=seen, in_window=bool(pub and pd.Timestamp(pub) > pd.Timestamp(WSTART)),
                title=text[:30], coverage="full", excerpt=text, _code=code)


def mkpack(docs):
    codes = sorted({d["_code"] for d in docs})
    comp = [dict(code=c, name=f"N{c}", coverage="NEW_EVENTS", documents=[{k: v for k, v in d.items() if k != "_code"} for d in docs if d["_code"] == c]) for c in codes]
    idx = {d["source_id"]: dict(content_hash="h" + d["source_id"], source_type=d["source_type"]) for d in docs}
    return dict(trade_date="2026-10-27", cutoff=CUT, window_start=WSTART, companies=comp, doc_index=idx, official_coverage={"twse_material": "OK"}, pack_hash="p")


def card(cid, ticker, sid, quote, action, *, strength="strong", etype="litigation", **kw):
    c = dict(card_id=cid, ticker=ticker, event_type=etype, event_time="2026-10-26", facts=[dict(source_id=sid, quote=quote, claim=quote)],
             interpretation="影響獲利與營收", novelty="新公告", expectation_comparison="unknown", counter_evidence="尚未確認金額", alternative_explanations="",
             unconfirmed="", within_season=True, horizon_note="", invalidation_conditions="", recheck_by="2026-10-28", proposed_action=action,
             rationale_vs_f4="事件風險", evidence_strength=strength, impact_uncertainty="medium")
    c.update(kw); return c


def ctx(**kw):
    c = dict(first_day=False, candidates=[dict(code=x, cand_rank=k + 1, legal=True) for k, x in enumerate(["1101", "1102", "1103", "1104", "1105", "1106", "2330"])],
             held={"1101": 10000, "1102": 5000, "1103": 1000, "2330": 2000}, pending_buys=["1104", "1105", "1106", "2330"])
    c.update(kw); return c


def prop(cards=(), A=(), B=(), lift=(), **kw):
    p = dict(cards=list(cards), layer_A=list(A), layer_B=list(B), lift=list(lift), no_change_note="", coverage_notes="")
    p.update(kw); return p


def rs(t, kind, event_id=None):
    return dict(ticker=t, kind=kind, set_on="2026-10-27", expires_on="2026-11-09", event_id=event_id or f"{t}:E0", persist=True)


def val(p, pack, c=None, quota=None, active=(), td="2026-10-27"):
    return V.validate(p, pack, c or ctx(), cfg=CFG, quota=quota or dict(A_codes=[]), active=list(active), trade_date=td, cutoff=CUT)


Q = "公司接獲法院起訴狀, 求償金額新台幣十億元"
PACK = mkpack([doc("E1", "1101", "公告: " + Q + "。本公司將依法處理。"), doc("N1", "1104", "鉅亨網報導: 1104 主要客戶取消大額訂單, 公司證實。", typ="news"),
               doc("E2", "1102", "1102 公告: 子公司工廠火災, 停工評估中, 影響產能約三成。"), doc("E3", "1103", "1103 公告: 會計師出具保留意見之查核報告。"),
               doc("E4", "1105", "1105 公告: 主管機關裁處罰鍰新台幣五千萬元。"), doc("E9", "9999", "9999 公告: 無關")])
B1 = lambda act="REDUCE", cid="C1": (card(cid, "1101", "E1", Q, act), dict(ticker="1101", card_id=cid, action=act, reason="x"))
VA = lambda t, sid, quote, cid: (card(cid, t, sid, quote, "VETO_BUY", etype="regulatory"), dict(ticker=t, card_id=cid, reason="x"))


# ---------------------------------------------------------------- A
def test_A_cap_across_reruns_weak_and_not_candidate():
    docs = [doc(f"N{k}", c, f"{c} 報導: 主管機關對公司展開調查, 公司證實收到函文。", typ="news") for k, c in enumerate(["1104", "1105", "1106", "2330"])]
    p = mkpack(docs); q = "主管機關對公司展開調查, 公司證實收到函文"
    cs = [VA(c, f"N{k}", q, f"C{k}") for k, c in enumerate(["1104", "1105", "1106", "2330"])]
    r1 = val(prop([x[0] for x in cs[:3]], A=[x[1] for x in cs[:3]]), p)
    assert sorted(a["ticker"] for a in r1["accepted"]["A"]) == ["1104", "1105", "1106"]
    r2 = val(prop([x[0] for x in cs], A=[x[1] for x in cs]), p, quota=r1["quota_after"])
    assert "2330" not in [a["ticker"] for a in r2["accepted"]["A"]] and any(x["item"] == "2330" and "上限" in x["reason"] for x in r2["rejected"])
    r3 = val(prop([x[0] for x in cs[:3]], A=[x[1] for x in cs[:3]]), p, quota=r2["quota_after"])
    assert len(r3["accepted"]["A"]) == 3                                                   # 同三檔重跑不重扣
    w = card("W", "1104", "N1", "主要客戶取消大額訂單, 公司證實", "VETO_BUY", strength="weak")
    assert not val(prop([w], A=[dict(ticker="1104", card_id="W", reason="x")]), PACK)["accepted"]["A"]
    n = card("Z", "9999", "E9", "9999 公告: 無關", "VETO_BUY")
    assert not val(prop([n], A=[dict(ticker="9999", card_id="Z", reason="x")]), PACK)["accepted"]["A"]


def test_A_on_already_restricted_rejected_and_over_cap_is_today_only():
    c, it = VA("1104", "N1", "主要客戶取消大額訂單, 公司證實", "C1")
    r = val(prop([c], A=[it]), PACK, active=[rs("1104", "NO_ADD")])
    assert not r["accepted"]["A"] and "生效" in r["rejected"][0]["reason"]
    full = [rs(t, "NO_ADD") for t in ("2001", "2002", "2003", "2004", "2005")]
    r = val(prop([c], A=[it]), PACK, active=full)
    assert r["accepted"]["A"] == [dict(ticker="1104", card_id="C1", event_id=r["accepted"]["A"][0]["event_id"], persist=False)]


# ---------------------------------------------------------------- B
def test_B_news_only_rejected_primary_accepted_without_shares():
    p = mkpack([doc("N5", "1101", "報導: " + Q, typ="news")])
    r = val(prop([card("C2", "1101", "N5", Q, "REDUCE")], B=[dict(ticker="1101", card_id="C2", action="REDUCE", reason="x")]), p)
    assert not r["accepted"]["B"] and "一手" in r["rejected"][0]["reason"]
    c, it = B1()
    b = val(prop([c], B=[it]), PACK)["accepted"]["B"][0]
    assert set(b) == {"ticker", "action", "card_id", "event_id", "replaces"} and b["action"] == "REDUCE" and b["replaces"] is None


def test_B_time_unknown_not_held_and_reduce_under_one_lot():
    p = mkpack([doc("E8", "1101", "公告: " + Q, prec="unknown", pub=None)])
    assert not val(prop([card("C1", "1101", "E8", Q, "EXIT_REVIEW")], B=[dict(ticker="1101", card_id="C1", action="EXIT_REVIEW", reason="x")]), p)["accepted"]["B"]
    r = val(prop([card("C1", "1105", "E4", "主管機關裁處罰鍰新台幣五千萬元", "EXIT_REVIEW")], B=[dict(ticker="1105", card_id="C1", action="EXIT_REVIEW", reason="x")]), PACK)
    assert not r["accepted"]["B"] and "持股" in r["rejected"][0]["reason"]
    r = val(prop([card("C1", "1103", "E3", "會計師出具保留意見之查核報告", "REDUCE", etype="audit_opinion")], B=[dict(ticker="1103", card_id="C1", action="REDUCE", reason="x")]), PACK)
    assert not r["accepted"]["B"] and "一張" in r["rejected"][0]["reason"]                # 1000 股 × 50% 不足一張


def test_R10_restricted_ticker_rejected_but_cap_to_exit_escalation_accepted():
    c, it = B1("REDUCE")
    r = val(prop([c], B=[it]), PACK, active=[rs("1101", "CAP", event_id="1101:E1")])
    assert not r["accepted"]["B"] and "生效" in r["rejected"][0]["reason"]
    c, it = B1("EXIT_REVIEW")
    r = val(prop([c], B=[it]), PACK, active=[rs("1101", "CAP", event_id="1101:E1")])          # 同一事件 → 不算升級
    assert not r["accepted"]["B"]
    r = val(prop([c], B=[it]), PACK, active=[rs("1101", "CAP", event_id="1101:Eold")])
    assert r["accepted"]["B"][0]["action"] == "EXIT_REVIEW" and r["accepted"]["B"][0]["replaces"] == "1101:Eold"


def test_no_add_escalates_to_B_on_new_event_only():
    """10/24 稽核 B1: 持股被 A 暫緩 (NO_ADD) 後出現新的重大一手事件 → B 減碼/出場可升級 (取代 NO_ADD); 同一事件不算"""
    for act in ("REDUCE", "EXIT_REVIEW"):
        c, it = B1(act)
        r = val(prop([c], B=[it]), PACK, active=[rs("1101", "NO_ADD", event_id="1101:Eold")])
        assert r["accepted"]["B"][0]["action"] == act and r["accepted"]["B"][0]["replaces"] == "1101:Eold", r["rejected"]
        r = val(prop([c], B=[it]), PACK, active=[rs("1101", "NO_ADD", event_id="1101:E1")])
        assert not r["accepted"]["B"]


def test_R5_B_over_active_cap_rejected():
    full = [rs(t, "NO_ADD") for t in ("2001", "2002", "2003", "2004", "2005")]
    c, it = B1()
    r = val(prop([c], B=[it]), PACK, active=full)
    assert not r["accepted"]["B"] and "上限" in r["rejected"][0]["reason"]


# ---------------------------------------------------------------- LIFT
def test_R6_lift_needs_new_primary_document():
    p = mkpack([doc("E7", "1101", "1101 公告: 本公司與原告達成和解, 訴訟撤回, 無須賠償。"), doc("N7", "1101", "報導: 1101 傳出與原告和解, 訴訟可能撤回。", typ="news")])
    ok = card("L1", "1101", "E7", "本公司與原告達成和解, 訴訟撤回, 無須賠償", "LIFT")
    r = val(prop([ok], lift=[dict(ticker="1101", card_id="L1", reason="x")]), p, active=[rs("1101", "EXIT")])
    assert [x["ticker"] for x in r["accepted"]["LIFT"]] == ["1101"]
    news = card("L2", "1101", "N7", "1101 傳出與原告和解, 訴訟可能撤回", "LIFT")
    r = val(prop([news], lift=[dict(ticker="1101", card_id="L2", reason="x")]), p, active=[rs("1101", "EXIT")])
    assert not r["accepted"]["LIFT"] and "一手" in r["rejected"][0]["reason"]
    r = val(prop([ok], lift=[dict(ticker="1101", card_id="L1", reason="x")]), p, active=[])
    assert not r["accepted"]["LIFT"] and "限制" in r["rejected"][0]["reason"]


# ---------------------------------------------------------------- P3 / P4: C 已關閉
def test_P3_P4_layers_schema_and_prompt_have_no_C(monkeypatch):
    import pytest
    from src.events import research as R
    real = EC.load                                                                       # 不依賴設定檔現值 (10/26 晚會改成 true)
    for allow, mode in ((False, "shadow"), (True, "enabled")):
        monkeypatch.setattr(EC, "load", lambda a=allow: dict(real(), allow_enabled=a))
        assert EC.resolve_mode("enabled", ("A", "B"))[0] == mode
    assert EC.resolve_mode("shadow", ("A", "B"))[1] == ("A", "B")
    for bad in (("B",), ("C",), ("A", "C"), ("A", "B", "C")):
        with pytest.raises(ValueError): EC.resolve_mode("shadow", bad)
    assert "layer_C" not in R.SCHEMA["properties"] and "PREFER_ADD" not in R.ACTIONS and "LIFT" in R.ACTIONS
    assert not any(s in R.ANALYZE_SYSTEM for s in ("INITIAL_SELECTION", "layer_C", "SWAP"))


# ---------------------------------------------------------------- 亂碼與 C
def test_garbage_and_layer_C_never_accepted_and_never_raise():
    bad = [None, {}, dict(cards="x", layer_A=5), dict(cards=[{"card_id": 1}], layer_A=[{"ticker": None}], layer_B=[{"ticker": "1101", "action": "SELL_ALL", "shares": 10 ** 9}]),
           prop(layer_C=dict(decision="SWAP", swaps=[dict(remove="1101", add="1104")], initial_selection=["1104"])),
           prop([card("C1", "1101", "E1", Q, "REDUCE", target_shares=0, weight=0.5)], B=[dict(ticker="1101", card_id="C1", action="REDUCE", reason="x", shares=99999)])]
    for p in bad:
        r = val(p, PACK)
        assert set(r["accepted"]) == {"A", "B", "LIFT"}
    r = val(bad[-1], PACK)
    assert r["accepted"]["B"] == [dict(ticker="1101", action="REDUCE", card_id="C1", event_id=r["accepted"]["B"][0]["event_id"], replaces=None)]

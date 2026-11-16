"""
事件層端到端 (離線, 錄製的 2026-10-15 官方資料; trade_date 2026-10-16) — 計畫步驟 6、8 (D1–D5、I1–I4、I6)。
用已保存的合成研究目錄 (不呼叫 API) 跑 daily.run; 真實 D-Plan 與 9 項自檢。
"""
import json, os, sys
import pytest
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.live import daily as D
from src.engine.decide import LedgerState
from src.events import config as EC, store as ST, restrict as RS
sys.path.insert(0, os.path.join(RV, "tests"))
from test_live import raw, T, NEED, pytestmark  # noqa: F401  (共用離線快取 fixture 與 skip 條件)

QT = "主管機關對本公司展開調查並處以罰鍰, 公司證實收到函文"


def _research(tmp, name, *, A=(), B=(), cands=()):
    d = tmp / name; d.mkdir()
    docs, cards = {}, []
    for k, (t, act) in enumerate([(t, "VETO_BUY") for t in A] + list(B)):
        docs[t] = [dict(source_id=f"E{k}", source_type="primary_official", publisher="twse_material", url="https://openapi.twse.com.tw/v1/opendata/t187ap04_L",
                        published_at="2026-10-15T15:00:00+08:00", time_precision="second", first_seen_at="2026-10-15T16:00:00+08:00", in_window=True,
                        title=f"{t} 調查", coverage="full", excerpt=f"{t} 公告: {QT}。")]
        cards.append(dict(card_id=f"C{k}", ticker=t, event_type="regulatory", event_time="2026-10-15", facts=[dict(source_id=f"E{k}", quote=QT, claim="主管機關調查")],
                          interpretation="調查可能影響營運與獲利", novelty="新公告", expectation_comparison="unknown", counter_evidence="金額未確認", alternative_explanations="",
                          unconfirmed="結果", within_season=True, horizon_note="", invalidation_conditions="調查結案", recheck_by=T, proposed_action=act,
                          rationale_vs_f4="暫緩新增曝險", evidence_strength="strong", impact_uncertainty="high"))
    comp = [dict(code=c, name=c, coverage="NEW_EVENTS" if c in docs else "NO_NEW_EVENT", documents=docs.get(c, [])) for c in sorted(set(cands) | set(docs))]
    pack = dict(trade_date=T, cutoff="2026-10-15T20:00:00+08:00", window_start="2026-10-14T13:30:00+08:00", companies=comp, official_coverage={"twse_material": "OK"},
                doc_index={x["source_id"]: dict(content_hash="h" + x["source_id"], source_type="primary_official") for v in docs.values() for x in v}, pack_hash="synthetic")
    prop = dict(cards=cards, layer_A=[dict(ticker=t, card_id=f"C{k}", reason="x") for k, t in enumerate(A)],
                layer_B=[dict(ticker=t, card_id=f"C{len(A) + k}", action=a, reason="x") for k, (t, a) in enumerate(B)], lift=[], no_change_note="", coverage_notes="")
    for n, o in (("pack", pack), ("proposal", prop), ("meta", dict(ok=True, phase="draft", llm=dict(served_model="synthetic")))):
        (d / f"{n}.json").write_text(json.dumps(o, ensure_ascii=False), encoding="utf-8")
    return str(d)


@pytest.fixture()
def iso(raw, monkeypatch, tmp_path):
    monkeypatch.setattr(ST, "QDIR", str(tmp_path / "quota"))
    return raw


def _enable(monkeypatch, start="2026-10-27"):
    real = EC.load
    monkeypatch.setattr(EC, "load", lambda: (lambda c: dict(c, allow_enabled=True, restrictions=dict(c["restrictions"], start=start)))(real()))


def _doc(r):
    return json.load(open(os.path.join(RV, r["run_dir"], r["dplan_file"]), encoding="utf-8"))


def _orders(r):
    return json.load(open(os.path.join(RV, r["run_dir"], "frozen_orders.json"), encoding="utf-8"))["orders"]


def test_rerun_after_research_failure_retries(iso, monkeypatch):
    """10/24 稽核 D1: 研究失敗 (DEGRADED) 後同一晚重跑 → 重新研究, 不沿用失敗結果; 研究成功的 run 照舊沿用"""
    from src.events import pipeline as EP
    _enable(monkeypatch); out = str(iso / "runs"); calls = []
    monkeypatch.setattr(EP, "research_with_deadline", lambda s, **kw: calls.append(kw["phase"]) or dict(ok=False, error="APIConnectionError: simulated", dir=None, meta={}))
    kw = dict(first_day=True, offline=True, out_root=out, events="enabled", layers=("A", "B"))
    r1 = D.run(T, **kw); r2 = D.run(T, **kw)
    assert r1["event_overlay"]["status"] == "DEGRADED" and not r2.get("reused") and len(calls) == 2
    rd = _research(iso, "ok")
    D.run(T, research_dir=rd, **kw)
    assert D.run(T, research_dir=rd, **kw).get("reused")


def test_overlay_exception_degrades_instead_of_crash(iso, monkeypatch):
    """10/24 稽核 D3: 研究結果異常讓事件層丟例外 → 當作研究失敗, 送「F4 + 生效中限制」(DEGRADED), 不讓整晚交不出件"""
    from src.events import validate as V
    _enable(monkeypatch); out = str(iso / "runs")
    base = D.run(T, first_day=True, offline=True, out_root=out)
    monkeypatch.setattr(V, "validate", lambda *a, **k: (_ for _ in ()).throw(AttributeError("'list' object has no attribute 'get'")))
    r = D.run(T, first_day=True, offline=True, out_root=out, events="enabled", layers=("A", "B"), research_dir=_research(iso, "r", A=["2330"]))
    assert r["status"] == "DEGRADED" and r["orders_sha256"] == base["orders_sha256"] and all(c["ok"] for c in r["self_check"])
    assert any("例外" in n for n in r["notes"])


def test_blocked_events_falls_back_to_pure_f4(iso, monkeypatch):
    """10/24 使用者決定: AI 方案與「F4 + 生效中限制」都沒過自檢 → 程式自動改送純 F4 (DEGRADED, 可上傳), 不由人決定"""
    from src.events import overlay as EO
    _enable(monkeypatch); out = str(iso / "runs")
    base = D.run(T, first_day=True, offline=True, out_root=out)
    monkeypatch.setattr(EO, "enrich_doc", lambda doc, **kw: dict(doc, schema_version="0"))      # 讓 AI、R 兩個方案都過不了 schema
    r = D.run(T, first_day=True, offline=True, out_root=out, events="enabled", layers=("A", "B"), research_dir=_research(iso, "r2", A=["2330"]))
    assert r["status"] == "DEGRADED" and r["event_overlay"]["ai_variant"] == "F4" and r["dplan_file"].endswith(f"{T}.json")
    assert r["orders_sha256"] == base["orders_sha256"] and any("純 F4" in n for n in r["notes"])


def test_I1_I2_I4_off_shadow_and_enabled_refused(iso, monkeypatch):
    out = str(iso / "runs")
    r0 = D.run(T, first_day=True, offline=True, out_root=out)
    r_off = D.run(T, first_day=True, offline=True, out_root=out, events="off")
    assert r_off["decision_id"] == r0["decision_id"] and r_off.get("reused")
    buys = sorted(o["ticker"] for o in _orders(r0) if o["side"] == "BUY")
    rd = _research(iso, "r1", A=buys[:1], cands=buys)
    r1 = D.run(T, first_day=True, offline=True, out_root=out, events="shadow", layers=("A", "B"), research_dir=rd)
    assert r1["event_overlay"]["mode"] == "shadow" and [a["ticker"] for a in r1["event_overlay"]["accepted"]["A"]] == buys[:1]
    assert _doc(r1)["orders"] == _doc(r0)["orders"]                                             # shadow 不改待上傳檔
    sh = json.load(open(os.path.join(RV, r1["run_dir"], "event_overlay", "SHADOW_NOT_FOR_UPLOAD_" + r1["dplan_file"]), encoding="utf-8"))
    assert buys[0] not in {o["ticker"] for o in sh["orders"]}
    real = EC.load; monkeypatch.setattr(EC, "load", lambda: dict(real(), allow_enabled=False))      # 不依賴設定檔現值 (10/26 晚會改成 true)
    r4 = D.run(T, first_day=True, offline=True, out_root=out, events="enabled", layers=("A", "B"), research_dir=rd, force=True)   # allow_enabled=false
    assert r4["event_overlay"]["mode"] == "shadow" and any("allow_enabled" in n for n in r4["event_overlay"]["notes"])


def test_I3_D3_D4_enabled_first_day(iso, monkeypatch):
    out = str(iso / "runs")
    r0 = D.run(T, first_day=True, offline=True, out_root=out)
    buys = sorted(o["ticker"] for o in _orders(r0) if o["side"] == "BUY")
    _enable(monkeypatch)
    r = D.run(T, first_day=True, offline=True, out_root=out, events="enabled", layers=("A", "B"), research_dir=_research(iso, "r", A=buys[:3], cands=buys))
    assert r["status"] in ("OK", "DEGRADED") and r["event_overlay"]["submittable_variant"] == "AI" and all(c["ok"] for c in r["self_check"]), r["self_check"]
    doc = _doc(r)
    assert not set(buys[:3]) & {o["ticker"] for o in doc["orders"]} and len(doc["orders"]) == len(_doc(r0)["orders"])          # 被擋 3 檔, 補位 3 檔
    ev_obs = [o for o in doc["observations"] if o.get("topic") == "corporate_event"]
    assert len(ev_obs) == 3 and all(QT in o["statement"] for o in ev_obs)
    assert {n["ticker"] for n in doc["no_trade_decisions"]} >= set(buys[:3])
    assert "AI 只提供事件研究" in doc["market_view"]["logic"] and doc["agent_metadata"]["model_provider"] == "anthropic"
    assert os.path.exists(os.path.join(RV, r["run_dir"], "frozen_orders_F4_baseline.json"))
    delta = json.load(open(os.path.join(RV, r["run_dir"], "event_overlay", "restrictions_delta.json"), encoding="utf-8"))
    assert delta["mode"] == "enabled" and sorted(x["ticker"] for x in delta["new"]) == buys[:3]


def test_I6_D1_D2_next_day_cites_snapshot_and_keeps_selling(iso, monkeypatch):
    """前一交易日 (10/15) 已送出的 run 帶 5 檔持久限制 (含出場); 10/16 沒有新研究文件 → 仍引用原始來源快照、續賣、不買回"""
    out = str(iso / "runs"); _enable(monkeypatch, start="2026-10-01")
    r0 = D.run(T, first_day=True, offline=True, out_root=out)
    held = {o["ticker"]: o["shares"] for o in _orders(r0)}; hk = sorted(held)
    fact = lambda t: [dict(source_id="E0", source_type="primary_official", publisher="twse_material", url=f"https://openapi.twse.com.tw/v1/opendata/t187ap04_L#{t}",
                           published_at="2026-10-14T15:00:00+08:00", first_seen_at="2026-10-14T16:00:00+08:00", title=f"{t} 公告", quote=QT)]
    TDX = D.trading_days(); cfg = EC.restrict_cfg(EC.load())
    rs = [dict(RS.new_restriction(dict(ticker=t, card_id="C0", event_id=f"{t}:E0"), k, trade_date="2026-10-15", TD=TDX, cfg=cfg, held=held, facts=fact(t)))
          for t, k in zip(hk[:5], ["EXIT", "CAP", "NO_ADD", "EXIT", "NO_ADD"])]
    prev = os.path.join(out, "2026-10-15", "prev"); os.makedirs(os.path.join(prev, "event_overlay"))
    json.dump(dict(trade_date="2026-10-15", mode="enabled", variant="AI", new=rs, lifted=[]), open(os.path.join(prev, "event_overlay", "restrictions_delta.json"), "w", encoding="utf-8"))
    with open(os.path.join(out, "registry.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(trade_date="2026-10-15", decision_id="prev", status="OK", run_dir=os.path.relpath(prev, RV))) + "\n")
    from src.live import reconcile as RC
    RC.record_submission(out, "2026-10-15", "prev", "x", "2026-10-14T20:00:00+08:00", "confirmed")
    st = LedgerState(shares=held, cash=0.05e9)
    buys = sorted(o["ticker"] for o in _orders(r0) if o["side"] == "BUY")
    rd = _research(iso, "r2", A=[t for t in buys if t not in hk[:5]][:3], cands=buys)                # 今日再加 3 檔 A (超過上限 → 只當天)
    r = D.run(T, offline=True, out_root=out, state_override=st, events="enabled", layers=("A", "B"), research_dir=rd)
    assert r["status"] in ("OK", "DEGRADED") and all(c["ok"] for c in r["self_check"]), r["self_check"]
    assert sorted(r["event_overlay"]["active"]) == sorted(f"{t}:{k}" for t, k in zip(hk[:5], ["EXIT", "CAP", "NO_ADD", "EXIT", "NO_ADD"]))
    doc = _doc(r); od = {o["ticker"]: o for o in doc["orders"]}
    for t in hk[:5]: assert not (t in od and od[t]["side"] == "BUY"), t
    assert od[hk[0]]["side"] == "SELL" and od[hk[3]]["side"] == "SELL"
    urls = {s["url"] for s in doc["sources"]}
    assert all(any(u.endswith("#" + t) for u in urls) for t in hk[:5])                                  # 原始來源快照 (不在今日證據包)
    assert len(doc["sources"]) <= 50 and len(doc["observations"]) <= 100 and len(doc["inferences"]) <= 60 and len(doc["no_trade_decisions"]) <= 30
    acc = r["event_overlay"]["accepted"]["A"]
    assert len(acc) == 3 and not any(a["persist"] for a in acc)

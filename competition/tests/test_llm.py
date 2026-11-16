"""
Claude 文字層測試 (不呼叫真實 API: 以假回應取代 _call_json)。
驗證: 數字被鎖定、捏造數字被拒、超長被拒、未知 key 被拒、API 失敗退回模板、策略文件字數檢查與 Word 填寫。
"""
import copy, json, os, sys
import pytest
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.live import llm as L


def _doc():
    return {"observations": [{"obs_id": "O1", "source_ref": ["S1"], "statement": "可選池 149 檔: 近 20 日報酬 2.10%", "values": {"capw_ret20_pct": 2.1}},
                             {"obs_id": "O2", "source_ref": ["S1"], "statement": "2330 前日收盤 1000; 殖利率(%) 1.004", "values": {"DY": 1.004, "prev_close": 1000.0}}],
            "market_view": {"basis_refs": ["O1"], "logic": "依凍結規則調整 1 筆, 預估委託後現金 2.00%", "regime": "neutral", "stance": "neutral",
                            "posture": {"net_exposure_intent": "hold", "target_cash_pct_range": [0.01, 0.03]}, "counter_evidence": "策略不擇時"},
            "inferences": [{"inf_id": "I1", "premise_refs": ["O1"], "logic": "排名仍在續抱緩衝內且偏離小於 2 個百分點, 不交易", "conclusion": "維持", "counter_evidence": None}],
            "decisions": [{"decision_id": "D1", "ticker": "2330", "action": "ADD", "target_weight": 0.21, "inference_refs": ["I1"], "risk_check": "目標 ≤ 25% 上限"}],
            "no_trade_decisions": [], "orders": [{"ticker": "2330", "side": "BUY", "shares": 1000, "decision_ref": "D1"}],
            "sources": [{"source_id": "S1"}], "agent_metadata": {"model_provider": "other", "model_version": "rule"}}


def _fake(items):
    return lambda *a, **k: ({"items": items}, {"model": "claude-opus-5-5", "input_tokens": 100, "output_tokens": 50})


def test_narrate_accepts_valid_and_rejects_invented_numbers(monkeypatch):
    monkeypatch.setattr(L, "_call_json", _fake([
        {"key": "market_view.logic", "text": "本日依凍結的四因子規則僅調整 1 筆部位, 預估委託後現金約 2.00%, 不做市場擇時。"},
        {"key": "obs.O1.statement", "text": "可選池共 149 檔, 近 20 日報酬 2.10%, 預期下月上漲 15%"},        # 捏造 15 → 拒
        {"key": "inf.I1.logic", "text": "短"},                                                              # 太短 → 拒
        {"key": "dec.D9.risk_check", "text": "不存在的 key"},                                               # 未知 → 拒
    ]))
    d = _doc(); new, rep = L.narrate(d)
    assert rep["accepted"] == 1 and len(rep["rejected"]) == 3
    assert new["market_view"]["logic"].startswith("本日") and new["observations"][0]["statement"] == d["observations"][0]["statement"]
    assert new["orders"] == d["orders"] and new["decisions"][0]["target_weight"] == 0.21
    assert new["agent_metadata"]["model_provider"] == "anthropic" and new["agent_metadata"]["input_tokens"] == 100


def test_numbers_must_come_from_the_fields_own_facts(monkeypatch):
    """稽核 #2: 數字只能來自該欄位自己引用的事實; 文件別處出現過的數字 (15、12、8、99) 或別檔代號也不行"""
    d = _doc()
    d["observations"].append({"obs_id": "O3", "source_ref": ["S1"], "statement": "其他 15 12 8 99 2454", "values": {"a": 15.0, "b": 12.0, "c": 8.0, "d": 99.0, "e": 2454.0}})
    for s in ("預期下月上漲 15%", "目標報酬 12%", "預期年化報酬 8%", "上漲 99%", "與 2454 同步走強"):
        monkeypatch.setattr(L, "_call_json", _fake([{"key": "inf.I1.logic", "text": f"排名仍在續抱緩衝內, 近 20 日報酬 2.10%; {s}"}]))
        new, rep = L.narrate(d)
        assert rep["accepted"] == 0 and rep["rejected"], (s, rep)
    monkeypatch.setattr(L, "_call_json", _fake([{"key": "inf.I1.logic", "text": "可選池 149 檔、近 20 日報酬 2.10%; 2330 偏離未超過 2 個百分點, 今日不交易"}]))
    new, rep = L.narrate(d)
    assert rep["accepted"] == 1, rep


def test_narrate_api_failure_returns_template(monkeypatch):
    def boom(*a, **k): raise RuntimeError("network down")
    monkeypatch.setattr(L, "_call_json", boom)
    d = _doc(); new, rep = L.narrate(d)
    assert new is d and "network down" in rep["error"]


def test_strategy_document_length_retry(monkeypatch):
    calls = []
    def fake(system, user, schema, **k):
        calls.append(1)
        if len(calls) == 1: return {"name": "一" * 25, "theme": "主題", "philosophy": "理" * 150}, {"model": "m"}
        return {"name": "主動台股四因子ETF", "theme": "以殖利率、外資持股、營收驚喜與趨勢四因子選股", "philosophy": "理" * 150}, {"model": "m"}
    monkeypatch.setattr(L, "_call_json", fake)
    out, meta = L.strategy_document({"x": 1})
    assert meta["attempts"] == 2 and L.char_len(out["name"]) <= 20


def test_strategy_document_name_must_start_with_zhudong(monkeypatch):
    """官方範例: ETF 名稱開頭須為「主動」二字"""
    calls = []
    def fake(system, user, schema, **k):
        calls.append(user)
        name = "台股四因子智選主動ETF" if len(calls) == 1 else "主動台股四因子智選ETF"
        return {"name": name, "theme": "主題", "philosophy": "理" * 150}, {"model": "m"}
    monkeypatch.setattr(L, "_call_json", fake)
    out, meta = L.strategy_document({"x": 1})
    assert out["name"] == "主動台股四因子智選ETF" and meta["attempts"] == 2 and "主動" in calls[1]


def test_fill_docx(tmp_path):
    pytest.importorskip("docx")
    from src.live import strategy_doc as SD
    p = str(tmp_path / "t.docx")
    SD.fill_docx({"name": "測試名稱", "theme": "測試主題", "philosophy": "理念" * 60}, p)
    import docx
    t = docx.Document(p).tables[0]
    assert t.rows[0].cells[1].text == "測試名稱" and t.rows[2].cells[1].text.startswith("理念")


def test_strategy_spec_declares_event_layer_from_config():
    """說明書規格要宣告事件層 A、B 與現金補足規則, 數字取自設定檔 (D-Plan 指南: 推論須與說明書宣告一致)"""
    from src.live import strategy_doc as SD
    from src.events import config as EC
    c = EC.load(); s = json.dumps(SD.spec(), ensure_ascii=False)
    for x in (f"{c['restrictions']['days']} 個交易日", f"{c['restrictions']['max_active']} 檔", f"{c['layer_A']['max_codes_per_trade_date']} 檔",
              f"{c['layer_B']['daily_event_sell_cap_nav']:.0%}", f"{c['layer_B']['reduce_max_fraction']:.0%}", f"前 {c['candidate_top_k']} 名",
              "暫緩買進", "減碼", "出場", "現金補足", "主動台股四因子智選ETF", "出場不受此限",
              "人員只負責執行程式與上傳", "依排名遞補", "自動改用純四因子", "上漲減下跌", "投資目標"):
        assert x in s, x
    assert "無人工介入" not in s and "上漲天數比例" not in s           # 10/24 稽核: 人員會執行與上傳, 不能宣稱無人工; CNTD60 是上漲減下跌


def test_env_file_not_in_configs():
    """金鑰不得放在 configs/ (會被雜湊進 code_version、打包進 release zip)"""
    import glob
    for f in glob.glob(os.path.join(RV, "configs", "*")):
        assert "sk-ant-" not in open(f, encoding="utf-8", errors="ignore").read()
    gi = open(os.path.join(RV, ".gitignore"), encoding="utf-8-sig").read()
    assert ".env" in gi


def test_number_check_comma_and_percent():
    allowed = {float(x) for x in ("1.945", "60", "0.0805", "0.1005", "1234567")}
    toks = L._nums("殖利率 1.945,60日上漲天數; 現金區間 8.05%～10.05%; 成交 1,234,567 元; 預期 15%")
    assert "1.94560" not in toks and {"1.945", "60", "8.05", "10.05", "1234567", "15"} <= set(toks)
    assert all(L._num_ok(t, allowed) for t in ("1.945", "60", "8.05", "10.05", "1234567"))
    assert not L._num_ok("15", allowed) and not L._num_ok("1.96", allowed) and L._num_ok("1.95", allowed)   # 1.945→1.95 是合法四捨五入


def test_flag_fact_numbers_allowed_but_not_research_numbers(monkeypatch):
    """交易所注意／處置事實裡的日期與數字可以寫進反方證據; 研究結果 (例如公告後 5 日超額報酬 −0.83%) 不在事實裡 → 退回"""
    d = _doc()
    d["observations"].append({"obs_id": "O3", "source_ref": ["S1"], "topic": "exchange_flag",
                              "statement": "證交所公告 2330 台積電: 近 5 個交易日公布注意 1 次 (2026-10-15); 最近一次: 收盤價價差達360.00元﹝第十一款﹞",
                              "values": {"n_notice_5d": 1.0, "in_disposal": 0.0}})
    d["inferences"][0]["premise_refs"].append("O3"); d["inferences"][0]["counter_evidence"] = "證交所 2026-10-15 公布注意; 依宣告規則不因此調整委託"
    ok = "證交所於 2026-10-15 公布 2330 注意交易資訊 (六日收盤價價差達 360.00 元, 第十一款); 本 ETF 依宣告規則不因此調整委託"
    monkeypatch.setattr(L, "_call_json", _fake([{"key": "inf.I1.counter_evidence", "text": ok}]))
    assert L.narrate(d)[1]["accepted"] == 1
    monkeypatch.setattr(L, "_call_json", _fake([{"key": "inf.I1.counter_evidence", "text": ok + "; 研究顯示公告後 5 日平均超額報酬 -0.83%"}]))
    assert L.narrate(d)[1]["accepted"] == 0

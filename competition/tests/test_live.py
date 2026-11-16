"""
Phase 6 故障情境測試 (離線, 用 data_live/raw 已錄製的 2026-10-15 官方資料; trade_date 2026-10-16)。
來源斷線、過期 ETF、部分因子缺值、DataPack 缺結算/日期不符、重複啟動、冪等、長假後首日、對帳不符、回執未確認、D-Plan 竄改。
"""
import copy, glob, json, os, shutil, sys
import numpy as np, pandas as pd, pytest
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.live import daily as D, feeds as F, datapack as DP, reconcile as RC, dplan as DPL, factors as FX, flags as FL
from src.engine.decide import LedgerState

T, ASOF = "2026-10-16", "2026-10-15"
NEED = [f"{s}/{ASOF}" for s in ("twse_quotes", "tpex_quotes", "twse_bwibbu", "tpex_pe", "twse_qfiis", "tpex_qfii", "twse_exright", "tpex_exright")]
NEED += [f"{s}/{ASOF}" for s in FL.SOURCES]
pytestmark = pytest.mark.skipif(not all(os.path.exists(os.path.join(F.RAW, n + ".raw")) for n in NEED[:8]), reason="live cache missing (run scripts/p6_fetch_history.py)")


@pytest.fixture()
def raw(tmp_path, monkeypatch):
    for n in NEED:
        for ext in (".raw", ".meta.json"):
            p = os.path.join(F.RAW, n + ext)
            if os.path.exists(p):
                q = tmp_path / "raw" / (n + ext); q.parent.mkdir(parents=True, exist_ok=True); shutil.copy(p, q)
    monkeypatch.setattr(F, "RAW", str(tmp_path / "raw"))
    return tmp_path


def _dp(tmp, **kw):
    d = DP.synthesize(LedgerState(cash=1e9), D.TEAM, T, None, {}); d.update(kw)
    p = tmp / "dp.json"; p.write_text(json.dumps(d), encoding="utf-8"); return str(p), d


def test_first_day_ok_and_idempotent(raw):
    out = str(raw / "runs")
    r1 = D.run(T, first_day=True, offline=True, out_root=out)
    assert r1["status"] in ("OK", "DEGRADED") and all(c["ok"] for c in r1["self_check"]) and 20 <= r1["n_orders"] <= 30
    r2 = D.run(T, first_day=True, offline=True, out_root=out)
    assert r2.get("reused") and r2["decision_id"] == r1["decision_id"]


def test_lock_prevents_concurrent_run(raw):
    out = str(raw / "runs"); os.makedirs(out, exist_ok=True); open(os.path.join(out, ".lock"), "w").write("999")
    with pytest.raises(RuntimeError):
        D.run(T, first_day=True, offline=True, out_root=out)


def test_datapack_missing_settlement_blocks(raw):
    p, _ = _dp(raw, missing=["prev_settlement"], account=None, holdings=None, as_of_date=None)
    r = D.run(T, p, offline=True, out_root=str(raw / "runs"))
    assert r["status"] == "BLOCKED_DATAPACK" and "dplan_file" not in r


def test_datapack_trade_date_mismatch_blocks(raw):
    p, _ = _dp(raw, trade_date="2026-10-19")
    assert D.run(T, p, offline=True, out_root=str(raw / "runs"))["status"] == "BLOCKED_DATAPACK"


def test_datapack_nav_inconsistency_reported():
    d = DP.synthesize(LedgerState(shares={"2330": 1000}, cash=1e6), D.TEAM, T, ASOF, {"2330": 1000.0})
    d["account"]["nav_tradable"] += 5000
    assert any("nav_tradable" in x for x in DP.validate(d, D.TEAM, T))


def test_datapack_nav_gap_over_1pct_blocks():
    """10/24 稽核: 淨值與 現金+持股×收盤 差超過 1% = 持股清單可能不完整 → 不能照常下單 (會把漏列的股票再買一次)"""
    d = DP.synthesize(LedgerState(shares={"2330": 1000}, cash=1e6), D.TEAM, T, ASOF, {"2330": 1000.0})
    d["account"]["nav_tradable"] *= 1.02
    with pytest.raises(DP.DataPackBlocked):
        DP.validate(d, D.TEAM, T)


def test_foreign_feed_missing_degrades_but_valid(raw):
    for s in ("twse_qfiis", "tpex_qfii"):
        for ext in (".raw", ".meta.json"): os.remove(raw / "raw" / s / (ASOF + ext))
    r = D.run(T, first_day=True, offline=True, out_root=str(raw / "runs"))
    assert r["status"] == "DEGRADED" and any("F_HOLD" in n or "qfii" in n for n in r["notes"]) and all(c["ok"] for c in r["self_check"])


def _drop(raw, src, key=ASOF):
    for ext in (".raw", ".meta.json"):
        p = raw / "raw" / src / (key + ext)
        if p.exists(): os.remove(p)


def test_qfiis_missing_keeps_listed_stocks_in_pool(raw):
    """稽核 #1: MI_QFIIS 缺時上市股發行股數改用前一有資料日 / TEJ shares_k, 可選池不應縮成只剩櫃買股"""
    full = D.build_inputs(ASOF, T, offline=True)
    _drop(raw, "twse_qfiis")
    miss = D.build_inputs(ASOF, T, offline=True)
    assert (miss["elig"] == full["elig"]).all() and miss["elig"]["2330"]
    assert any("twse_qfiis" in m for m in miss["missing"])


def test_qfiis_missing_with_holdings_does_not_sell_listed_stocks(raw):
    out = str(raw / "runs")
    r0 = D.run(T, first_day=True, offline=True, out_root=out)
    rdir = glob.glob(str(raw / "runs" / T / "*"))[0]
    fz = json.load(open(os.path.join(rdir, "frozen_orders.json"), encoding="utf-8"))
    closes = FX.live_day(ASOF, offline=True)[0].close.to_dict()
    held = {o["ticker"]: o["shares"] for o in fz["orders"] if o["side"] == "BUY"}
    cash = 1e9 - sum(q * closes[c] for c, q in held.items())
    dp = DP.synthesize(LedgerState(shares=held, cash=cash), D.TEAM, T, ASOF, closes)
    p = raw / "dp_held.json"; p.write_text(json.dumps(dp), encoding="utf-8")
    _drop(raw, "twse_qfiis")
    r = D.run(T, str(p), offline=True, out_root=str(raw / "runs_held"))
    assert r["status"] == "DEGRADED", r["notes"]
    sold = [o for o in json.load(open(glob.glob(str(raw / "runs_held" / T / "*" / "frozen_orders.json"))[0], encoding="utf-8"))["orders"] if o["action"] == "SELL_ALL"]
    assert len(sold) <= 3, sold


def test_pool_too_small_blocks(raw, monkeypatch):
    orig = D.build_inputs
    def shrunk(*a, **k):
        inp = orig(*a, **k); e = inp["elig"].copy(); e.iloc[100:] = False; inp["elig"] = e; return inp
    monkeypatch.setattr(D, "build_inputs", shrunk)
    r = D.run(T, first_day=True, offline=True, out_root=str(raw / "runs"))
    assert r["status"] == "BLOCKED_POOL" and "dplan_file" not in r


def _first_day_doc(raw):
    r = D.run(T, first_day=True, offline=True, out_root=str(raw / "runs"))
    rdir = glob.glob(str(raw / "runs" / T / "*"))[0]
    return r, json.load(open(os.path.join(rdir, r["dplan_file"]), encoding="utf-8"))


def test_facts_cite_the_sources_their_values_come_from(raw):
    """稽核 #8: 殖利率 = TEJ 每股股利 ÷ 收盤、營收與 60 日報酬含 TEJ 歷史 → 出處要有 TEJ (vendor); BWIBBU 只作監控, 不得被因子事實引用"""
    r, doc = _first_day_doc(raw)
    sid = {s["source_id"]: s for s in doc["sources"]}
    tej = [k for k, s in sid.items() if s["authority"] == "vendor" and "TEJ" in s["name"]]
    bw = [k for k, s in sid.items() if "BWIBBU" in s["name"]]
    stock = [o for o in doc["observations"] if o["topic"] == "stock_factors"]
    assert tej and stock and all(c["ok"] for c in r["self_check"])
    for o in stock:
        assert set(tej) <= set(o["source_ref"]) and not set(bw) & set(o["source_ref"]), o
        if "DY" in o["values"]: assert "TEJ" in o["statement"], o["statement"]


def test_reasons_use_the_engine_tilt_rank():
    """稽核 #3: 引擎用傾斜權重排名選股; 理由裡的名次必須是那個名次 (分數第 1、傾斜權重極小的持股要被出清, 理由不可寫分數名次)"""
    from test_engine import make_md, scores_for, cfg
    from src.engine.snapshot import build_asof_snapshot
    from src.engine.decide import decide
    n = 60
    mcap = np.linspace(2, 1, n)[None, :] * np.ones((3, 1)) * 1e5; mcap[:, -1] = 1.0
    md = make_md(T=3, n=n, mcap=mcap); sc = scores_for(md); sc[:, -1] = 10.0
    x, c = md.codes[-1], cfg()
    snap = build_asof_snapshot(md, 0, sc, "2024-01-02")
    st = LedgerState(shares={x: 1000}, cash=1e9 - 100_000)
    fo = decide(snap, st, c); tr = D.tilt_ranks(snap, c)
    act = {o["ticker"]: o["action"] for o in fo.orders}
    assert act[x] == "SELL_ALL" and tr[x] > c.n + c.buffer_extra
    assert sorted(t for t, a in act.items() if a == "BUY") == sorted(t for t, r in tr.items() if r <= c.n)
    src = [dict(source_id="S1", authority="other", url="u", name="n", content_as_of="2024-01-01T14:30:00+08:00", fetched_at="2024-01-01T20:00:00+08:00", kind="quotes")]
    doc = DPL.build(team_id="T", trade_date="2024-01-02", asof="2024-01-01", fo=fo, held=st.shares, cash=st.cash, nav=1e9,
                    close={k: 100.0 for k in md.codes}, factors={k: {"score": float(sc[0, j])} for j, k in enumerate(md.codes)}, ranks=tr,
                    n_pool=n, cfg=c, sources=src, market=dict(capw_ret20=0.0, up_share=0.5), code_version="t",
                    run_started_at="2024-01-01T20:00:00+08:00", run_completed_at="2024-01-01T20:01:00+08:00")
    logic = {i["conclusion"].split()[0]: i["logic"] for i in doc["inferences"][1:]}
    assert f"傾斜權重排名 {tr[x]} " in logic[x] and "分數排名" not in logic[x]
    b = next(t for t, a in act.items() if a == "BUY")
    assert f"傾斜權重排名 {tr[b]}/{n}" in logic[b]


def _held_datapack(raw, tamper=None):
    """首日委託成交後的持股 → 同格式 DataPack (收盤 = 官方行情); tamper = (代號, 收盤價) 竄改一檔"""
    D.run(T, first_day=True, offline=True, out_root=str(raw / "runs0"))
    fz = json.load(open(glob.glob(str(raw / "runs0" / T / "*" / "frozen_orders.json"))[0], encoding="utf-8"))
    closes = FX.live_day(ASOF, offline=True)[0].close.to_dict()
    held = {o["ticker"]: o["shares"] for o in fz["orders"] if o["side"] == "BUY"}
    dp = DP.synthesize(LedgerState(shares=held, cash=1e9 - sum(q * closes[c] for c, q in held.items())), D.TEAM, T, ASOF, closes)
    if tamper:
        h = next(h for h in dp["holdings"] if h["code"] == tamper[0]); dp["account"]["nav_tradable"] += h["shares"] * (tamper[1] - h["close_price"])
        h["close_price"] = tamper[1]
    p = raw / "dp_held.json"; p.write_text(json.dumps(dp), encoding="utf-8")
    return str(p), dp, closes


def test_datapack_close_matches_quotes(raw):
    p, dp, _ = _held_datapack(raw)
    r = D.run(T, p, offline=True, out_root=str(raw / "runs"))
    ck = {c["check"]: c for c in r["self_check"]}
    assert ck["9_datapack_close_match"]["ok"] and r["status"] in ("OK", "DEGRADED"), ck["9_datapack_close_match"]


def test_datapack_close_tampered_blocks(raw):
    """稽核 #5: 資料包收盤價與官方行情差超過 1 個升降單位 → BLOCKED_SELFCHECK"""
    _, dp0, closes = _held_datapack(raw)
    c = dp0["holdings"][0]["code"]
    p, _, _ = _held_datapack(raw, tamper=(c, closes[c] * 1.03))
    r = D.run(T, p, offline=True, out_root=str(raw / "runs"))
    ck = {x["check"]: x for x in r["self_check"]}
    assert r["status"] == "BLOCKED_SELFCHECK" and not ck["9_datapack_close_match"]["ok"] and c in ck["9_datapack_close_match"]["detail"]


def test_datapack_with_bom_loads(tmp_path):
    d = DP.synthesize(LedgerState(cash=1e9), D.TEAM, T, None, {})
    p = tmp_path / "dp_bom.json"; b = "﻿".encode("utf-8") + json.dumps(d).encode("utf-8"); p.write_bytes(b)
    dp, sha = DP.load(str(p))
    import hashlib
    assert dp["trade_date"] == T and sha == "sha256:" + hashlib.sha256(b).hexdigest()


@pytest.mark.parametrize("body", [
    json.dumps({"stat": "很抱歉，沒有符合條件的資料!"}, ensure_ascii=False).encode("utf-8"),
    b"<html><head><title>Too Many Requests</title></head><body>please slow down ........</body></html>",
    json.dumps({"stat": "OK", "fields": ["證券代號", "證券名稱", "殖利率(%)", "股利年度", "本益比", "股價淨值比", "財報年/季"], "data": []}).encode("utf-8"),
])
def test_refresh_never_overwrites_good_cache_with_bad_response(raw, monkeypatch, body):
    """稽核 #4: 重抓時「200 且 > 50 bytes」的錯誤回應 (查無資料、限流頁、空表) 不得覆蓋好的快取"""
    import requests
    p = raw / "raw" / "twse_bwibbu" / (ASOF + ".raw"); pm = p.with_name(ASOF + ".meta.json")
    good, good_meta = p.read_bytes(), pm.read_bytes()
    class R: status_code, content = 200, body
    monkeypatch.setattr(requests, "get", lambda *a, **k: R())
    monkeypatch.setattr(F.time, "sleep", lambda s: None)
    with pytest.raises((F.FeedError, F.FeedMissing)):
        F.fetch("twse_bwibbu", ASOF, refresh=True)
    assert p.read_bytes() == good and pm.read_bytes() == good_meta
    df, _ = F.get("twse_bwibbu", ASOF, offline=True)
    assert len(df) > 100


def test_code_version_ignores_line_endings(tmp_path, monkeypatch):
    """稽核 #7: 同樣內容的 CRLF / LF checkout → 同一個 code_version; 內容不同 → 不同"""
    for name, nl in (("lf", b"\n"), ("crlf", b"\r\n")):
        root = tmp_path / name; (root / "src").mkdir(parents=True); (root / "configs").mkdir()
        (root / "src" / "a.py").write_bytes(b"x = 1" + nl + b"y = 2" + nl)
        (root / "configs" / "rules.yaml").write_bytes(b"k: v" + nl)
    v = {}
    for name in ("lf", "crlf"):
        monkeypatch.setattr(D, "RV", str(tmp_path / name)); v[name] = D.code_version()
    assert v["lf"] == v["crlf"]
    (tmp_path / "lf" / "src" / "a.py").write_bytes(b"x = 2\n"); monkeypatch.setattr(D, "RV", str(tmp_path / "lf"))
    assert D.code_version() != v["lf"]


def test_active_share_nan_is_not_a_pass(raw, monkeypatch):
    """AS 算出 NaN 時不得靜默通過: 標示未檢查並降級"""
    import src.compliance.etf_snapshot as ES
    monkeypatch.setattr(ES, "latest_snapshot", lambda asof: (pd.DataFrame({"etf": ["00980A"]}), os.path.join(RV, "outputs", "p4", "etf_holdings_snapshot.csv")))
    monkeypatch.setattr(D, "benchmarks_from_snapshot", lambda df, td, max_age_days=14: ({"00980A": {"2330": 0.1}}, None))
    monkeypatch.setattr(D, "as_table", lambda w, b: pd.DataFrame({"etf": ["00980A"], "uniform": [np.nan], "weighted": [np.nan]}))
    r = D.run(T, first_day=True, offline=True, out_root=str(raw / "runs"))
    assert r["status"] == "DEGRADED" and any("AS" in n and "NaN" in n for n in r["notes"]), r["notes"]


def test_no_code_path_fetches_moneydj():
    """D4-2: MoneyDJ 條款禁止 AI 用途 → 不再有抓取函式與 fetch-etf 指令 (已存的 10/18 原始頁仍可解析)"""
    import src.compliance.etf_snapshot as ES
    assert not hasattr(ES, "fetch_all") and hasattr(ES, "parse_page")
    assert "fetch-etf" not in open(os.path.join(RV, "scripts", "daily.py"), encoding="utf-8").read()


@pytest.mark.parametrize("age,used", [(30, True), (50, False)])
def test_stale_etf_snapshot_used_up_to_45_days_with_note(raw, monkeypatch, age, used):
    import src.compliance.etf_snapshot as ES
    snap = pd.read_csv(os.path.join(RV, "outputs", "p4", "etf_holdings_snapshot.csv"), dtype={"code": str, "etf": str})
    snap["content_as_of"] = str((pd.Timestamp(T) - pd.Timedelta(days=age)).date())
    monkeypatch.setattr(ES, "latest_snapshot", lambda asof: (snap, os.path.join(RV, "outputs", "p4", "etf_holdings_snapshot.csv")))
    r = D.run(T, first_day=True, offline=True, out_root=str(raw / "runs"))
    if used:
        assert r.get("active_share_min") and any(f"{age} 日前" in n for n in r["notes"]), r["notes"]
    else:
        assert not r.get("active_share_min") and any("AS 未檢查" in n for n in r["notes"]), r["notes"]


def _openapi_rev(rows):
    return json.dumps([{"出表日期": "1151112", "資料年月": ym, "公司代號": c, "公司名稱": "x", "產業別": "x",
                        "營業收入-當月營收": str(rev), "營業收入-上月營收": "1", "營業收入-去年當月營收": str(ly),
                        "營業收入-上月比較增減(%)": "0", "營業收入-去年同月增減(%)": str((rev / ly - 1) * 100),
                        "累計營業收入-當月累計營收": "1", "累計營業收入-去年累計營收": "1", "累計營業收入-前期比較增減(%)": "0", "備註": "-"}
                       for ym, c, rev, ly in rows], ensure_ascii=False).encode("utf-8")


def _cache(raw, src, key, b):
    import hashlib
    d = raw / "raw" / src; d.mkdir(parents=True, exist_ok=True)
    (d / f"{key}.raw").write_bytes(b)
    (d / f"{key}.meta.json").write_text(json.dumps(dict(source=src, key=key, url=F.URLS[src](key), authority=F.AUTHORITY[src],
                                                         fetched_at=f"{key}T20:00:00+08:00", sha256=hashlib.sha256(b).hexdigest(), bytes=len(b))), encoding="utf-8")


def test_openapi_revenue_parser_matches_reported_yoy():
    """D4-1: 月營收改用證交所/櫃買 OpenAPI; 年增率照舊由當月/去年當月營收計算, 應與表上的年增率欄相同"""
    D_ = F.parse_openapi_revenue(_openapi_rev([("11509", "1101", 14321556, 13306676), ("11509", "2330", 300, 200)]))
    assert D_.loc["1101", "ym"] == pd.Timestamp("2026-09-01") and abs(D_.loc["1101", "yoy"] - 7.626848357921993) < 1e-9
    assert abs(D_.loc["2330", "yoy"] - 50.0) < 1e-9


def test_latest_only_revenue_never_fetched_for_a_past_date(raw, monkeypatch):
    """OpenAPI 只有最新一期: 過去日期沒有快取 → FeedMissing, 不得用今天的內容冒充過去 (前視)"""
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: (_ for _ in ()).throw(AssertionError("network called")))
    with pytest.raises(F.FeedMissing):
        F.fetch("twse_rev", "2026-10-15")


def test_official_revenue_release_is_first_seen_or_the_11th(raw):
    """可用日 = max(次月 11 日, 第一次在每日快照出現的日期)"""
    _cache(raw, "twse_rev", "2026-11-10", _openapi_rev([("11510", "1101", 110, 100)]))
    _cache(raw, "twse_rev", "2026-11-12", _openapi_rev([("11510", "1101", 110, 100), ("11510", "1102", 90, 100)]))
    rev, prov = FX.official_revenue(["2026-11-09", "2026-11-10", "2026-11-11", "2026-11-12"], offline=True)
    r = rev.set_index("code")
    assert r.loc["1101", "rel"] == pd.Timestamp("2026-11-11") and r.loc["1102", "rel"] == pd.Timestamp("2026-11-12")
    assert abs(r.loc["1102", "yoy"] + 10) < 1e-9 and {m["key"] for m in prov} == {"2026-11-10", "2026-11-12"}


def test_no_code_path_fetches_mopsov():
    for f in ("src/live/feeds.py", "src/live/factors.py", "src/live/daily.py", "scripts/daily.py", "scripts/p6_fetch_history.py"):
        s = open(os.path.join(RV, f), encoding="utf-8").read()
        assert "mopsov.twse.com.tw/nas" not in s and "mops_rev" not in s, f


def test_order_trigger_classification():
    """加碼/減碼是哪條規則觸發的 (decide 的條件, 由現權重、宣告權重、前日現金比反推)"""
    c = D.CFG
    assert DPL.order_trigger("ADD", 0.0341, 0.0387, 0.0993, c, False) == "cash_topup"     # 10/20 演練: 差 0.46 個百分點, 現金 9.93%
    assert DPL.order_trigger("ADD", 0.02, 0.05, 0.02, c, False) == "rebalance"
    assert DPL.order_trigger("ADD", 0.04, 0.045, 0.02, c, False, s=0.2) == "rebalance"   # 預算縮放前目標 6.5%
    assert DPL.order_trigger("TRIM", 0.099, 0.09, 0.02, c, False) == "cap"
    assert DPL.order_trigger("TRIM", 0.09, 0.06, 0.02, c, False) == "rebalance"
    assert DPL.order_trigger("TRIM", 0.246, 0.235, 0.02, c, True) == "cap"
    assert DPL.order_trigger("BUY", 0.0, 0.03, 0.02, c, False) == "new" and DPL.order_trigger("SELL_ALL", 0.03, 0.0, 0.02, c, False) == "exit"


def test_add_trim_reasons_state_the_rule_that_fired(raw):
    """10/20 演練的 19 筆加碼都寫「差距超過 2 個百分點」, 實際差 0.09–1.59、真正原因是現金 >5% 補足 → 理由必須寫觸發的規則與個股依據"""
    p, dp, _ = _held_datapack(raw)
    r = D.run(T, p, offline=True, out_root=str(raw / "runs"))
    rdir = glob.glob(str(raw / "runs" / T / "*"))[0]
    doc = json.load(open(os.path.join(rdir, r["dplan_file"]), encoding="utf-8"))
    fz = json.load(open(os.path.join(rdir, "frozen_orders.json"), encoding="utf-8"))
    nav, cash = dp["account"]["nav_tradable"], dp["account"]["cash"]
    px = {h["code"]: h["close_price"] for h in dp["holdings"]}; sh = {h["code"]: h["shares"] for h in dp["holdings"]}
    dec = {d["decision_id"]: d for d in doc["decisions"]}; inf = {i["inf_id"]: i for i in doc["inferences"]}
    obs = {o["obs_id"]: o for o in doc["observations"]}
    adds = [o for o in doc["orders"] if dec[o["decision_ref"]]["action"] in ("ADD", "TRIM")]
    assert adds, "fixture should produce ADD/TRIM orders on day 2"
    for o in adds:
        d = dec[o["decision_ref"]]; i = inf[d["inference_refs"][0]]; c0 = sh.get(o["ticker"], 0) * px[o["ticker"]] / nav
        trig = DPL.order_trigger(d["action"], c0, d["target_weight"], cash / nav, D.CFG, o["ticker"] == "2330", s=fz["evidence"]["budget_scale"])
        assert ("補足" in i["logic"]) == (trig == "cash_topup") and ("交易門檻" in i["logic"]) == (trig == "rebalance"), (trig, i["logic"])
        assert "差距超過" not in i["logic"] and "z " in i["logic"], i["logic"]
        port = [obs[x] for x in i["premise_refs"] if obs[x]["topic"] == "portfolio"]
        assert port and "cash_pct" in port[0]["values"], i["premise_refs"]
    stock = [ob for ob in doc["observations"] if ob["topic"] == "stock_factors" and "score" in ob["values"]]
    assert stock and all(k in stock[0]["values"] for k in ("z_DY", "z_F_HOLD", "z_REV_YOY_Z", "z_CNTD60"))
    assert any(obs[x]["topic"] == "portfolio" for x in doc["market_view"]["basis_refs"])      # 市場看法可以引用現金水位
    assert all(c["ok"] for c in r["self_check"])


def test_quotes_missing_blocks_prices(raw):
    for s in ("twse_quotes", "tpex_quotes"):
        for ext in (".raw", ".meta.json"): os.remove(raw / "raw" / s / (ASOF + ext))
    r = D.run(T, first_day=True, offline=True, out_root=str(raw / "runs"))
    assert r["status"] == "BLOCKED_PRICES" and "dplan_file" not in r


def test_cache_tamper_detected(raw):
    p = raw / "raw" / "twse_bwibbu" / (ASOF + ".raw"); p.write_bytes(p.read_bytes() + b" ")
    with pytest.raises(F.FeedError):
        F.fetch("twse_bwibbu", ASOF, offline=True)


def test_receivable_shares_not_tradable_and_holding_mismatch():
    dp = DP.synthesize(LedgerState(shares={"2330": 10000}, cash=1e7, receivable_shares={"6669": 500}), D.TEAM, T, ASOF, {"2330": 1000.0, "6669": 2000.0})
    st = DP.to_state(dp)
    assert "6669" not in st.shares and st.receivable_shares["6669"] == 500
    exp = LedgerState(shares={"2330": 11000}, cash=dp["account"]["cash"])
    rc = RC.reconcile(exp, {"n_orders": 1, "valid": True}, dp)
    assert rc["status"] == "MISMATCH" and any("2330" in x for x in rc["diffs"])


def test_holiday_asof():
    TD = D.trading_days()
    assert TD[TD < pd.Timestamp("2026-10-12")][-1] == pd.Timestamp("2026-10-08")      # 10/9–10/10 國慶連假
    assert pd.Timestamp("2026-10-23") not in TD and pd.Timestamp("2026-10-26") not in TD   # 10/23 颱風休市 (證交所 115/10/22 公告); 10/26 補假
    assert TD[TD < pd.Timestamp("2026-10-27")][-1] == pd.Timestamp("2026-10-22")
    assert D.closures() == {"2026-10-23"}


def test_resubmission_rules(tmp_path):
    root = str(tmp_path)
    assert RC.resubmit_allowed(root, T, "A")[0]
    RC.record_submission(root, T, "A", "x", "2026-10-15T20:00:00+08:00", "unknown")
    ok, why = RC.resubmit_allowed(root, T, "B"); assert not ok and "未確認" in why
    RC.record_submission(root, T, "A", "x", "2026-10-15T20:05:00+08:00", "confirmed")
    assert not RC.resubmit_allowed(root, T, "A")[0] and RC.resubmit_allowed(root, T, "B")[0]


def test_unknown_submission_resolved_by_platform_check(tmp_path):
    """10/25 紙上演練 A1: 按了送出卻沒等到收件確認 → unknown; 之後依平台查詢結果改 confirmed / not_received, 不能卡死這一天"""
    root = str(tmp_path)
    RC.record_submission(root, T, "A", "x", "2026-10-15T20:00:00+08:00", "confirmed")
    RC.record_submission(root, T, "B", "y", "2026-10-16T08:10:00+08:00", "unknown")
    assert not RC.resubmit_allowed(root, T, "C")[0]
    r = RC.resolve_unknown(root, T, received=False)                     # 平台沒收到 → 這筆不算送出, 有效的是前一筆 A
    assert r["platform_status"] == "not_received" and r["resolved_from"] == "unknown"
    assert [s["decision_id"] for s in RC.read_submissions(root)] == ["A"] and RC.resubmit_allowed(root, T, "B")[0]
    with pytest.raises(ValueError): RC.resolve_unknown(root, T, received=True)    # 最後一筆已不是 unknown
    RC.record_submission(root, T, "B", "y", "2026-10-16T08:20:00+08:00", "unknown")
    assert RC.resolve_unknown(root, T, received=True)["platform_status"] == "confirmed"
    assert [s["decision_id"] for s in RC.read_submissions(root)] == ["A", "B"] and not RC.resubmit_allowed(root, T, "B")[0]


def test_dplan_tamper_detected(raw):
    r = D.run(T, first_day=True, offline=True, out_root=str(raw / "runs"))
    rdir = os.path.join(RV, r["run_dir"]) if not os.path.isabs(r["run_dir"]) else r["run_dir"]
    rdir = glob.glob(str(raw / "runs" / T / "*"))[0]
    doc = json.load(open(os.path.join(rdir, r["dplan_file"]), encoding="utf-8"))
    st = LedgerState(**json.load(open(os.path.join(rdir, "state.json"), encoding="utf-8")))
    close = {o["ticker"]: 1.0 for o in doc["orders"]}
    import re
    for o in doc["observations"][1:]:
        m = re.match(r"(\d{4}) ", o["statement"])
        if m: close[m.group(1)] = o["values"]["prev_close"]
    bad = copy.deepcopy(doc); bad["orders"][0]["shares"] += 1000
    chk = dict((a, b) for a, b, _ in DPL.self_check(bad, nav=1e9, cash=1e9, held={}, close=close, cfg=D.CFG))
    assert not chk["2_official_formula"]
    bad2 = copy.deepcopy(doc); bad2["orders"][0]["shares"] = 1500
    chk2 = dict((a, b) for a, b, _ in DPL.self_check(bad2, nav=1e9, cash=1e9, held={}, close=close, cfg=D.CFG))
    assert not chk2["schema_4.3"]
    bad3 = copy.deepcopy(doc); bad3["decisions"][0]["inference_refs"] = ["I99"]
    assert not dict((a, b) for a, b, _ in DPL.self_check(bad3, nav=1e9, cash=1e9, held={}, close=close, cfg=D.CFG))["1_reference_chain"]


# ------------------------------------------------------------------ 方案 A: 交易所注意／處置只寫進 D-Plan 文字, 不改委託
def _flag_frames(rows):
    cols = ["code", "name", "market", "kind", "announce_date", "disp_start", "disp_end", "n_cum", "info"]
    return lambda s, key, **k: (pd.DataFrame(rows[s], columns=cols), {"source": s, "key": key, "sha256": "0" * 64})


def test_flag_parsers_read_recorded_lists():
    """證交所 notice/punish、櫃買 attention/disposal 的錄製查詢 (key = 決策資料日 d): 欄位、民國日期、代號、名稱去連結。
    注意依公告日查到 d 為止; 處置依處置期間查 [d, d + 14 日] (期間都與它重疊)"""
    for s in FL.SOURCES:
        df, m = F.get(s, ASOF, offline=True)
        assert len(df) and df.code.str.len().gt(0).all(), s
        assert (df.announce_date <= pd.Timestamp(ASOF)).all() if "notice" in s else (df.disp_end >= pd.Timestamp(ASOF)).all(), s
        assert set(df.kind) == {"notice" if "notice" in s else "disposal"} and set(df.market) == {s.split("_")[0]}, s
    n = F.get("twse_notice", ASOF, offline=True)[0]
    assert {"2026-10-13", "2026-10-14", "2026-10-15"} <= set(n[n.code == "2059"].announce_date.dt.strftime("%Y-%m-%d"))
    d = F.get("tpex_disposal", ASOF, offline=True)[0]; r = d[d.code == "8358"].iloc[0]
    assert (r.disp_start, r.disp_end, r["name"]) == (pd.Timestamp("2026-10-08"), pd.Timestamp("2026-10-15"), "金居")


def test_exchange_flag_window(monkeypatch):
    """注意: 公告日在 d 往前 5 個交易日內 (含 d); 處置: 處置期間涵蓋 T, 或 d 日公布; 只看官方名單; 晚於 d 的公告不算"""
    TD = pd.bdate_range("2026-10-01", "2026-10-31"); ts = pd.Timestamp
    ev = lambda code, kind, ann, s=pd.NaT, e=pd.NaT, mk="twse": dict(code=code, name="X", market=mk, kind=kind, announce_date=ts(ann),
                                                                    disp_start=ts(s), disp_end=ts(e), n_cum="1", info="i")
    rows = {"twse_notice": [ev("1111", "notice", "2026-10-09"),                       # d−4 → 算
                            ev("2222", "notice", "2026-10-08"),                       # d−5 → 不算
                            ev("9999", "notice", "2026-10-15")],                      # 不在官方名單
            "twse_disposal": [ev("3333", "disposal", "2026-10-07", "2026-10-08", "2026-10-16"),   # 涵蓋 T
                              ev("4444", "disposal", "2026-10-07", "2026-10-08", "2026-10-15"),   # T 前結束
                              ev("5555", "disposal", "2026-10-15", "2026-10-16", "2026-10-22")],  # d 日公布
            "tpex_notice": [ev("6666", "notice", "2026-10-16", mk="tpex")],           # 晚於 d
            "tpex_disposal": []}
    monkeypatch.setattr(F, "get", _flag_frames(rows))
    flags, provs, latest = FL.exchange_flags("2026-10-15", "2026-10-16", TD, ["1111", "2222", "3333", "4444", "5555", "6666"])
    assert sorted(flags) == ["1111", "3333", "5555"] and len(provs) == 4 and latest == "2026-10-15"
    assert flags["5555"][0]["kind"] == "disposal" and flags["5555"][0]["disp_start"] == "2026-10-16" and flags["1111"][0]["date"] == "2026-10-09"


def test_flags_disclosed_without_changing_orders(raw):
    """方案 A: 被標記的股票有一筆事實, 寫進該檔推論的前提與反方證據; 市場看法引用摘要。委託與沒有清單時完全相同;
    清單抓不到 → 只記 note、狀態不變、D-Plan 不提注意／處置 (不把「沒抓到」寫成「沒有」)"""
    flags = FL.exchange_flags(ASOF, T, D.trading_days(), D.official150(), offline=True)[0]
    r1, doc = _first_day_doc(raw)
    for s in FL.SOURCES: _drop(raw, s)
    r0 = D.run(T, first_day=True, offline=True, out_root=str(raw / "runs_noflag"))
    doc0 = json.load(open(glob.glob(str(raw / "runs_noflag" / T / "*" / r0["dplan_file"]))[0], encoding="utf-8"))
    assert r1["orders_sha256"] == r0["orders_sha256"] and r1["status"] == r0["status"] and doc["orders"] == doc0["orders"]
    assert any("注意／處置清單未取得" in n for n in r0["notes"]) and not any("注意／處置清單未取得" in n for n in r1["notes"])
    assert not any(o["topic"].startswith("exchange_flag") for o in doc0["observations"])
    obs = {o["obs_id"]: o for o in doc["observations"]}
    import re
    fobs = {re.search(r"公告 (\d{4}) ", o["statement"]).group(1): k for k, o in obs.items() if o["topic"] == "exchange_flag"}
    hit = sorted(set(flags) & {o["ticker"] for o in doc["orders"]})
    assert hit and sorted(fobs) == hit, (hit, sorted(fobs))
    sid = {s["source_id"]: s for s in doc["sources"]}
    for c, k in fobs.items():                       # 只引用該檔所屬交易所的清單
        assert {sid[x]["authority"] for x in obs[k]["source_ref"]} == {flags[c][0]["market"]}, (c, obs[k]["source_ref"])
    dec = {d["decision_id"]: d for d in doc["decisions"]}; inf = {i["inf_id"]: i for i in doc["inferences"]}
    for o in doc["orders"]:
        i = inf[dec[o["decision_ref"]]["inference_refs"][0]]
        assert (fobs.get(o["ticker"]) in i["premise_refs"]) == (o["ticker"] in flags), o["ticker"]
        if o["ticker"] in flags: assert re.search("注意|處置", i["counter_evidence"]), i["counter_evidence"]
    summ = [k for k, o in obs.items() if o["topic"] == "exchange_flag_summary"]
    assert len(summ) == 1 and summ[0] in doc["market_view"]["basis_refs"]
    assert all(c["ok"] for c in r1["self_check"]) and all(c["ok"] for c in r0["self_check"])


def test_flagged_holding_without_trade_gets_its_own_reason():
    """不交易但被標記的持股: no_trade_decisions 指向一筆以標記事實為前提的推論; 沒被標記的仍用共用推論"""
    import re
    from types import SimpleNamespace
    held = {"2308": 400000, "2412": 4000000}; close = {"2308": 1000.0, "2412": 130.0}; nav = 1e9; cash = nav - 4e8 - 5.2e8   # 現金 8%
    fo = SimpleNamespace(orders=[], evidence={"est_cash_ratio": cash / nav, "posture": "hold", "budget_scale": 1.0})
    src = [dict(source_id="S1", authority="twse", url="u", name="n", content_as_of="2026-10-15T14:30:00+08:00", fetched_at="2026-10-15T20:00:00+08:00", kind="quotes"),
           dict(source_id="S2", authority="twse", url="u", name="n", content_as_of="2026-10-15T20:00:00+08:00", fetched_at="2026-10-15T20:00:00+08:00", kind="flags")]
    flags = {"2308": [dict(kind="notice", market="twse", name="台達電", date="2026-10-15", n_cum="1", info="收盤價價差達360.00元﹝第十一款﹞。", disp_start="", disp_end="")]}
    doc = DPL.build(team_id=D.TEAM, trade_date=T, asof=ASOF, fo=fo, held=held, cash=cash, nav=nav, close=close,
                    factors={c: {"score": 0.0} for c in held}, ranks={"2308": 5, "2412": 9}, n_pool=149, cfg=D.CFG, sources=src,
                    market=dict(capw_ret20=0.0, up_share=0.5), code_version="t", run_started_at="2026-10-15T20:00:00+08:00",
                    run_completed_at="2026-10-15T20:01:00+08:00", flags=flags)
    obs = {o["obs_id"]: o for o in doc["observations"]}; inf = {i["inf_id"]: i for i in doc["inferences"]}
    ntd = {n["ticker"]: n for n in doc["no_trade_decisions"]}
    i = inf[ntd["2308"]["reason_refs"][0]]
    assert any(obs[x]["topic"] == "exchange_flag" for x in i["premise_refs"]) and "S2" in obs[next(x for x in i["premise_refs"] if obs[x]["topic"] == "exchange_flag")]["source_ref"]
    assert ntd["2412"]["reason_refs"] == ["I1"] and re.search("注意", i["counter_evidence"])
    chk = dict((a, b) for a, b, _ in DPL.self_check(doc, nav=nav, cash=cash, held=held, close=close, cfg=D.CFG))
    assert chk["schema_4.3"] and chk["1_reference_chain"] and chk["7_coverage"]

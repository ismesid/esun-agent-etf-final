"""§6 防偷看：截斷（決定時間之後的新聞、價格、指數換成亂數，輸入 SHA-256 不變）、名單、工具"""
import copy, glob, json, os
import numpy as np, pandas as pd
import pytest
import common as C
import build_inputs as B
import market as M
import news as N
import market_public as MP

DAYS = ["2026-08-04", "2026-09-30", "2026-10-28"]


def _real(asof):
    start, end = B.news_window(asof)
    items = N.items_between(start, end)
    tx = MP.taiex(C.td_shift(asof, -70), asof)
    fnet = MP.foreign_net_series(C.td_list(C.td_shift(asof, -25), asof))
    return items, tx, fnet


@pytest.mark.parametrize("asof", DAYS)
def test_truncation_sha_invariant(asof):
    items, tx, fnet = _real(asof)
    mt = M.market_table(asof)
    text0, meta0 = B.assemble(asof, news_items=items, mt=mt, taiex=tx, fnet=fnet, prev=None)
    rng = np.random.default_rng(1)
    cut = C.cutoff_ts(asof)
    # 未來新聞：截止後 1 秒起的亂數新聞（含引用 150 檔代號的），以及截止後真的會出現的新聞
    fut = [dict(id=f"NFAKE{k}", published_at="2099-01-01T00:00:00+08:00", ts=cut + 1 + k * 977, codes=["2330"], title=f"假新聞{k} {rng.random()}",
                summary="", text="未來資訊" * 50) for k in range(200)]
    later = N.items_between(cut, cut + 3 * 86400) if os.path.exists(os.path.join(N.CACHE_DIR, f"{C.next_td(asof)}.json")) else []
    # 未來價格：price_panel asof 之後的列全部換亂數
    pp0 = M._PP
    pp = {k: v.copy() for k, v in M.price_panel().items()}
    t = pd.Timestamp(asof)
    for k, v in pp.items():
        fut_rows = v.index > t
        v.loc[fut_rows] = rng.random((int(fut_rows.sum()), v.shape[1])) * 1000
    M._PP = pp
    try:
        mt2 = M.market_table(asof)
    finally:
        M._PP = pp0
    tx2 = pd.concat([tx, pd.DataFrame({"close": rng.random(30) * 1e5, "chg": 0.0, "value_bn": 0.0},
                                      index=pd.bdate_range(t + pd.Timedelta(days=1), periods=30))])
    fn2 = pd.concat([fnet, pd.Series(rng.random(30) * 1e4, index=pd.bdate_range(t + pd.Timedelta(days=1), periods=30))])
    text1, meta1 = B.assemble(asof, news_items=items + later + fut, mt=mt2, taiex=tx2, fnet=fn2, prev=None)
    assert meta1["input_sha256"] == meta0["input_sha256"]
    assert text1 == text0
    assert "NFAKE" not in text1


@pytest.mark.parametrize("asof", DAYS)
def test_cutoff_boundary(asof):
    cut = C.cutoff_ts(asof)
    mk = lambda i, ts: dict(id=i, published_at="2026-01-01T00:00:00+08:00", ts=ts, codes=[], title=i, summary="", text="x" * 20)
    start, end = B.news_window(asof)
    sel = B.select_news([mk("A", end), mk("B", end + 1), mk("C", start), mk("D", start + 1)], start, end, set(C.codes150()))
    assert {x["id"] for x in sel} == {"A", "D"}


@pytest.mark.parametrize("asof", DAYS)
def test_universe_only_150(asof):
    items, tx, fnet = _real(asof)
    text, _ = B.assemble(asof, news_items=items, mt=M.market_table(asof), taiex=tx, fnet=fnet, prev=None)
    body = text.split("<stocks>\n", 1)[1].split("</stocks>", 1)[0]
    codes = [l.split(",")[0] for l in body.strip().splitlines()[1:]]
    assert codes == C.codes150() and len(codes) == 150
    assert B.news_lookup(text)                                    # 引用檢查用的對照表 = 實際送進去的新聞
    news =[json.loads(l) for l in text.split("<news>\n", 1)[1].split("\n</news>", 1)[0].splitlines() if l.strip()]
    assert all(set(n["codes"]) <= set(C.codes150()) for n in news)


def _runs():
    return sorted(glob.glob(os.path.join(C.RUNS, "*", "*", "fixed.json")))


def test_runs_weights_in_universe():
    off = set(C.codes150())
    for p in _runs():
        fx = C.jload(p)
        assert set(fx["weights"]) <= off, p
        assert 22 <= len(fx["weights"]) <= 30, p
        assert 0.02 - 1e-9 <= fx["cash"] <= 0.20 + 1e-9, p
        assert abs(sum(fx["weights"].values()) + fx["cash"] - 1) < 1e-6, p


def test_no_tool_calls():
    """CLI 輸出沒有任何網路工具、權限拒絕；參數確實關掉工具"""
    runs = sorted(glob.glob(os.path.join(C.RUNS, "*", "*", "meta.json")))
    assert runs, "還沒有任何 AI 執行紀錄"
    for p in runs:
        m = C.jload(p)
        assert m["tool_problems"] == [], p
        args = m["cli_args"]
        assert args[args.index("--tools") + 1] == "" and "--strict-mcp-config" in args and args[args.index("--setting-sources") + 1] == "local", p
        cj = C.jload(os.path.join(os.path.dirname(p), "cli.json"))
        stu = (cj.get("usage") or {}).get("server_tool_use") or {}
        assert not stu.get("web_search_requests") and not stu.get("web_fetch_requests"), p
        assert not cj.get("permission_denials"), p
        assert m["model"] in (cj.get("modelUsage") or {}), p


def test_input_files_match_meta():
    """存下的輸入檔就是送進 CLI 的那一份（SHA-256 一致）"""
    for p in sorted(glob.glob(os.path.join(C.RUNS, "*", "*", "meta.json"))):
        d = os.path.dirname(p)
        with open(os.path.join(d, "input.txt"), encoding="utf-8") as f:
            assert C.sha256_text(f.read()) == C.jload(p)["input_sha256"] == C.jload(os.path.join(d, "cli.json"))["_input_sha256"], d

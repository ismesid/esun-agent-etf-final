"""
事件研究的掛鐘截止與 final 退回 (計畫步驟 4 的 F2、F3)。不呼叫真實 API: run_research 以假函式取代。
"""
import datetime as dt, json, os, sys, time
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)
from src.events import pipeline as P, config as EC

KW = dict(trade_date="2026-10-27", asof="2026-10-23", prev_trading_day="2026-10-22", baseline={}, first_day=True, memory="m")


def _write_ok(d, tag):
    os.makedirs(d, exist_ok=True)
    for n, o in (("pack", dict(tag=tag)), ("proposal", dict(tag=tag)), ("meta", dict(ok=True, tag=tag))):
        json.dump(o, open(os.path.join(d, n + ".json"), "w", encoding="utf-8"))


def test_docset_ignores_news_page_noise_but_not_official_corrections():
    def pk(news_h, prim_h):
        docs = [dict(source_id="N1", source_type="news"), dict(source_id="E1", source_type="primary_official")]
        return dict(companies=[dict(documents=docs)], doc_index={"N1": dict(content_hash=news_h), "E1": dict(content_hash=prim_h)})
    assert P._docset(pk("a", "x")) == P._docset(pk("b", "x"))                                # 同一篇新聞, 頁面雜訊不同
    assert P._docset(pk("a", "x")) != P._docset(pk("a", "y"))                                # 官方公告更正


def test_urls_already_from_list_api_are_not_refetched():
    from src.events import sources as S
    api = {"N" + S.sha(S.canonical("https://news.cnyes.com/news/id/1"))[:12]}
    urls = [dict(url="https://news.cnyes.com/news/id/1?utm_source=x", src="web_search"), dict(url="https://www.cna.com.tw/news/a.aspx", src="list:cna_finance"),
            dict(url="https://www.cna.com.tw/news/a.aspx", src="web_search")]
    fetch, skipped = P._fetch_plan(urls, api, limit=40)
    assert [u["url"] for u in fetch] == ["https://www.cna.com.tw/news/a.aspx"] and len(skipped) == 1


def test_deadline_seconds():
    cfg = EC.load(); TZ = EC.TZ
    assert P.deadline_seconds("draft", cfg) == cfg["limits"]["max_wall_seconds"]
    assert P.deadline_seconds("final", cfg, now=dt.datetime(2026, 10, 27, 8, 30, tzinfo=TZ)) == 300
    assert P.deadline_seconds("final", cfg, now=dt.datetime(2026, 10, 27, 8, 40, tzinfo=TZ)) == 0


def test_F2_slow_research_is_abandoned_and_never_reused(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "RDIR", str(tmp_path))
    def slow(*, out, **kw):
        time.sleep(2.5); _write_ok(out, "late"); return dict(ok=True, dir=out)
    monkeypatch.setattr(P, "run_research", slow)
    t0 = time.time()
    r = P.research_with_deadline(0.5, phase="draft", **KW)
    assert not r["ok"] and "截止" in r["error"] and time.time() - t0 < 1.5
    time.sleep(2.5)                                                                          # 背景執行緒寫完
    assert P.latest("2026-10-27", "draft") is None


def test_F3_final_failure_falls_back_to_draft_then_fails_without_draft(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "RDIR", str(tmp_path))
    monkeypatch.setattr(P, "run_research", lambda *, out, **kw: dict(ok=False, error="HTTP 529", dir=out))
    r = P.research_with_deadline(5, phase="final", **KW)
    assert not r["ok"]
    _write_ok(os.path.join(str(tmp_path), "2026-10-27", "draft_200000"), "draft")
    r = P.research_with_deadline(5, phase="final", **KW)
    assert r["ok"] and r["proposal"]["tag"] == "draft" and "529" in r["meta"]["fallback"]

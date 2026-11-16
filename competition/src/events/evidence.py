"""
EvidencePack: 決策 cutoff 時已取得、且當時可得的事件文件, 依公司整理。
  深度集合 = F4 前 K 名 (候選排序) ∪ 所有持股 ∪ 當日 F4 待買; 官方清單另對 150 檔做輕量掃描 (只列標題與時間)
  事件窗口: (asof 前一交易日 13:30, cutoff]  — 涵蓋 asof 盤中與週末/假日; 與前一次決策窗口重疊一天, 以事件 ID/生命週期去重
           (若只用 asof 13:30 起算, asof 盤中發生的事件永遠不會是「新」事件)
  覆蓋狀態 (逐公司): NO_NEW_EVENT (來源都正常且窗口內無文件) / NEW_EVENTS / SOURCE_UNAVAILABLE / INSUFFICIENT_COVERAGE
"""
from __future__ import annotations
import hashlib, json, os, re
import pandas as pd
from . import config as C

EXCERPT_PRIMARY = 3000
EXCERPT_NEWS_WIN = 700


def names_map():
    p = os.path.join(C.RV, "..", "..", "factor_research", "official_universe_2026.csv")
    d = pd.read_csv(p, dtype={"ticker": str}, encoding="utf-8-sig")
    return dict(zip(d.ticker, d.name))


def short_names(name):
    """公司簡稱的比對字串 (去掉 -KY、*、空白)"""
    n = re.sub(r"[\s\*]|-KY$|KY$", "", str(name or ""))
    return [n] if len(n) >= 2 else []


def mentions(doc, code, name):
    if code in doc.get("codes", []): return True
    if doc.get("source_type") == "primary_official" and doc.get("codes"):
        return False                                   # 官方公告只歸屬發言公司 (內文提到他公司不算他公司的事件)
    t = (doc.get("title", "") + " " + doc.get("text", ""))
    if re.search(rf"(?<!\d){re.escape(code)}(?!\d)", t): return True
    return any(n in t for n in short_names(name))


def excerpt(doc, code, name):
    if doc["source_type"] == "primary_official": return doc["text"][:EXCERPT_PRIMARY]
    t = doc.get("text", ""); keys = [code] + short_names(name); spans = []
    for k in keys:
        for m in re.finditer(re.escape(k), t):
            spans.append((max(0, m.start() - EXCERPT_NEWS_WIN // 2), min(len(t), m.end() + EXCERPT_NEWS_WIN // 2)))
    spans.sort(); merged = []
    for a, b in spans:
        if merged and a <= merged[-1][1]: merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else: merged.append((a, b))
    out = " … ".join(t[a:b] for a, b in merged[:3])
    return (out or t[:EXCERPT_NEWS_WIN])[:2500]


def _ts(s):
    return pd.Timestamp(s) if s else None


def available(doc, cutoff):
    """cutoff 時是否已取得且已發布 (時間不明 → 只看取得時間, 並標記)"""
    if _ts(doc["first_seen_at"]) > cutoff: return False
    pub = _ts(doc.get("published_at"))
    return pub is None or pub <= cutoff


def build_pack(*, trade_date, asof, prev_trading_day, cutoff, baseline, docs, official_coverage, news_coverage, names=None, k=40):
    """baseline: dict(top=[{code, cand_rank, score_rank}], held={code: shares}, pending_buys=[...], target=[...])"""
    names = names or names_map()
    cutoff = pd.Timestamp(cutoff)
    w_start = pd.Timestamp(f"{prev_trading_day}T13:30:00+08:00")
    deep = [x["code"] for x in baseline["top"][:k]]
    deep += [c for c in sorted(baseline["held"]) if c not in deep]
    deep += [c for c in baseline.get("pending_buys", []) if c not in deep]
    avail = [d for d in docs if available(d, cutoff)]
    off_ok = all(v in ("OK", "EMPTY") for v in official_coverage.values())
    comp = []
    for c in deep:
        nm = names.get(c, "")
        ds = [d for d in avail if mentions(d, c, nm)]
        items = []
        for d in sorted(ds, key=lambda d: (d.get("published_at") or d["first_seen_at"]), reverse=True)[:12]:
            pub = _ts(d.get("published_at"))
            items.append(dict(source_id=d["source_id"], source_type=d["source_type"], publisher=d["publisher"], url=d["canonical_url"],
                              published_at=d.get("published_at"), time_precision=d.get("time_precision"), first_seen_at=d["first_seen_at"],
                              in_window=bool(pub is not None and pub > w_start), title=d.get("title", "")[:200], coverage=d.get("coverage", "full"),
                              excerpt=excerpt(d, c, nm)))
        new = [i for i in items if i["in_window"]]
        ncov = news_coverage.get(c, "NOT_SEARCHED")
        if not off_ok: status = "SOURCE_UNAVAILABLE"
        elif new: status = "NEW_EVENTS"
        elif ncov not in ("SEARCHED",): status = "INSUFFICIENT_COVERAGE"
        else: status = "NO_NEW_EVENT"
        tr = next((x for x in baseline["top"] if x["code"] == c), {})
        comp.append(dict(code=c, name=nm, cand_rank=tr.get("cand_rank"), score_rank=tr.get("score_rank"), held_shares=int(baseline["held"].get(c, 0)),
                         in_f4_target=c in baseline["target"], f4_pending_buy=c in baseline.get("pending_buys", []),
                         coverage=status, news_search=ncov, documents=items))
    deep_set = set(deep)
    scan = [dict(code=(d["codes"] or ["?"])[0], title=d["title"][:120], published_at=d.get("published_at"), source_id=d["source_id"])
            for d in avail if d["source_type"] == "primary_official" and _ts(d.get("published_at")) and _ts(d["published_at"]) > w_start
            and (d["codes"] or ["?"])[0] in names and (d["codes"] or ["?"])[0] not in deep_set]
    pack = dict(trade_date=trade_date, asof=str(asof), cutoff=cutoff.isoformat(), window_start=w_start.isoformat(),
                official_coverage=official_coverage, companies=comp, universe_scan_outside_deep=scan[:80],
                doc_index={d["source_id"]: dict(content_hash=d["content_hash"], source_type=d["source_type"], published_at=d.get("published_at"),
                                                first_seen_at=d["first_seen_at"], codes=d.get("codes", []), snapshot=d.get("snapshot"))
                           for d in avail if d["source_id"] in {i["source_id"] for x in comp for i in x["documents"]}})
    pack["pack_hash"] = hashlib.sha256(json.dumps({k: v for k, v in pack.items() if k != "doc_index"}, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return pack

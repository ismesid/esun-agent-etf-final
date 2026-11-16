"""
白名單媒體的新聞列表 (程式取得, 不經模型): 主要的新聞發現管道。
  cnyes_json: 鉅亨網台股新聞 API (含全文、發布時間、相關股票代號) → 直接成為文件 (快照 = API 原始 JSON)
  rss:        經濟日報 / 中央社 / 科技新報 / MoneyDJ / 工商時報 RSS → 標題或摘要提到深度集合公司時, 才以 safe_fetch 抓原文
所有列表 URL 固定在 configs/event_overlay.json news_lists; 取得一律走 safe_fetch (白名單 hostname 精確比對、擋內網、轉址逐跳檢查)。
"""
from __future__ import annotations
import datetime as dt, html as _html, json, os, re
import pandas as pd
from . import config as C, sources as S, evidence as E


def _strip(h):
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"(?s)<[^>]+>", " ", _html.unescape(h or "")))).strip()


def _cnyes_docs(b, stamp, snap):
    j = json.loads(b.decode("utf-8")); out = []
    for it in j.get("items", {}).get("data", []):
        try:
            pub = dt.datetime.fromtimestamp(int(it["publishAt"]), C.TZ).isoformat()
        except (KeyError, ValueError, TypeError):
            pub = None
        codes = re.findall(r"'code':\s*'(\d{4,6})'", str(it.get("market", ""))) if not isinstance(it.get("market"), list) else [m.get("code") for m in it["market"]]
        text = _strip(it.get("title", "")) + "\n" + _strip(it.get("content", ""))
        url = f"https://news.cnyes.com/news/id/{it.get('newsId')}"
        out.append(dict(source_id="N" + S.sha(S.canonical(url))[:12], canonical_url=S.canonical(url), publisher="鉅亨網", authority="media",
                        source_type="news", host="news.cnyes.com", published_at=pub, time_precision="second" if pub else "unknown",
                        first_seen_at=stamp.isoformat(), retrieved_at=stamp.isoformat(), updated_at=None, content_hash=S.sha(text),
                        snapshot=os.path.relpath(snap, C.RV), codes=[c for c in codes if c], title=_strip(it.get("title", ""))[:300],
                        text=text[:60000], coverage="full" if len(text) >= 400 else "partial_or_paywalled"))
    return out


def _rss_items(b):
    t = b.decode("utf-8", errors="replace"); out = []
    for it in re.findall(r"(?s)<item>(.*?)</item>", t):
        g = lambda tag: (re.search(rf"(?s)<{tag}[^>]*>(.*?)</{tag}>", it) or [None, ""])[1]
        link = _strip(g("link").replace("<![CDATA[", "").replace("]]>", ""))
        title = _strip(g("title").replace("<![CDATA[", "").replace("]]>", ""))
        desc = _strip(g("description").replace("<![CDATA[", "").replace("]]>", ""))
        pub = g("pubDate")
        try:
            pub = pd.Timestamp(_strip(pub)).tz_convert("Asia/Taipei").isoformat() if pub else None
        except (ValueError, TypeError):
            pub = S.parse_time(_strip(pub))
        out.append(dict(url=link, title=title, desc=desc, published_at=pub))
    return out


def discover(deep, names, window_start, *, cfg=None, session=None, resolver=None):
    """回傳 (docs_from_api, rss_candidates [{url,title,published_at,codes}], coverage {list_name: OK/SOURCE_UNAVAILABLE...})"""
    import socket
    cfg = cfg or C.load(); resolver = resolver or socket.getaddrinfo
    hosts = set(cfg["news_hosts"]) | set(cfg.get("list_hosts", []))
    ws = pd.Timestamp(window_start); stamp = C.now()
    docs, cands, cov = [], [], {}
    keys = {c: [c] + E.short_names(names.get(c, "")) for c in deep}
    for L in cfg.get("news_lists", []):
        try:
            pages = L.get("pages", 1); got = 0
            for pg in range(1, pages + 1):
                url = L["url"] + (f"&page={pg}" if L["type"] == "cnyes_json" and pg > 1 else "")
                final, status, hdr, b, enc = S.safe_fetch(url, hosts, max_bytes=cfg["limits"]["max_fetch_bytes"], timeout=cfg["limits"]["fetch_timeout_s"],
                                                          max_redirects=cfg["limits"]["max_redirects"], session=session, resolver=resolver)
                if status != 200: raise S.FetchRefused(f"HTTP {status}")
                d = os.path.join(S.RAW, "lists", L["name"]); os.makedirs(d, exist_ok=True)
                snap = os.path.join(d, stamp.strftime("%Y%m%dT%H%M%S") + f"_p{pg}" + (".json" if L["type"] == "cnyes_json" else ".xml"))
                open(snap, "wb").write(b)
                if L["type"] == "cnyes_json":
                    ds = _cnyes_docs(b, stamp, snap); got += len(ds)
                    for x in ds:
                        if x["published_at"] and pd.Timestamp(x["published_at"]) > ws and (set(x["codes"]) & set(deep) or any(E.mentions(x, c, names.get(c, "")) for c in deep)):
                            docs.append(S.save_doc(x))
                    if ds and min(pd.Timestamp(x["published_at"]) for x in ds if x["published_at"]) <= ws: break
                else:
                    for it in _rss_items(b):
                        got += 1
                        if not it["published_at"] or pd.Timestamp(it["published_at"]) <= ws: continue
                        blob = it["title"] + " " + it["desc"]
                        hit = [c for c, ks in keys.items() if any(k and k in blob for k in ks)]
                        if hit: cands.append(dict(url=it["url"], title=it["title"], published_at=it["published_at"], codes=hit, list=L["name"]))
            cov[L["name"]] = f"OK ({got} items)"
        except Exception as e:  # noqa: BLE001
            cov[L["name"]] = f"SOURCE_UNAVAILABLE: {type(e).__name__}: {str(e)[:100]}"
    return docs, cands, cov

"""
事件來源與受控取得。
  官方 (一手) 每日清單: TWSE/TPEx 重大訊息 (t187ap04)、處置、注意交易資訊 → 每次掃描整份存快照 (sha256), 逐筆轉成文件
  新聞: 只能由 safe_fetch 取得 — 白名單 hostname 精確比對、只允許 http(s)、DNS 解析後擋內網/本機/保留位址、
        轉址逐跳重新檢查、回應大小上限、逾時。模型不能直接取得網頁, 也不能指定白名單以外的網域。
文件 (data_live/events/docs/<doc_id>.json): source_id、canonical_url、publisher、source_type、published_at、time_precision、
  first_seen_at、retrieved_at、updated_at、content_hash、snapshot、codes、title、text、coverage
"""
from __future__ import annotations
import hashlib, html as _html, ipaddress, json, os, re, socket, time
from urllib.parse import urlsplit, urlunsplit, urljoin
from . import config as C

RAW = os.path.join(C.EV_ROOT, "raw")
DOCS = os.path.join(C.EV_ROOT, "docs")
UA = {"User-Agent": "Mozilla/5.0 (research; esun remediation_v1 event-overlay)"}

OFFICIAL = {   # feed: (url, authority)
    "twse_material": ("https://openapi.twse.com.tw/v1/opendata/t187ap04_L", "twse"),
    "tpex_material": ("https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap04_O", "tpex"),
    "twse_disposal": ("https://openapi.twse.com.tw/v1/announcement/punish", "twse"),
    "tpex_disposal": ("https://www.tpex.org.tw/openapi/v1/tpex_disposal_information", "tpex"),
    "twse_attention": ("https://openapi.twse.com.tw/v1/announcement/notice", "twse"),
    "tpex_attention": ("https://www.tpex.org.tw/openapi/v1/tpex_trading_warning_information", "tpex"),
}


class FetchRefused(RuntimeError):
    pass


def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ 受控 URL 取得
def canonical(url):
    p = urlsplit(url.strip())
    q = "&".join(x for x in p.query.split("&") if x and not x.lower().startswith(("utm_", "fbclid", "gclid")))
    return urlunsplit((p.scheme.lower(), (p.hostname or "").lower(), p.path or "/", q, ""))


def check_url(url, allowed_hosts, resolver=socket.getaddrinfo):
    """不合格 → FetchRefused。allowed_hosts: hostname 精確集合 (不以後綴比對)"""
    p = urlsplit(url)
    if p.scheme not in ("http", "https"): raise FetchRefused(f"scheme {p.scheme!r} not allowed")
    host = (p.hostname or "").lower()
    if not host or host not in allowed_hosts: raise FetchRefused(f"host {host!r} not in whitelist")
    if p.username or p.password: raise FetchRefused("credentials in URL")
    if p.port not in (None, 80, 443): raise FetchRefused(f"port {p.port} not allowed")
    try:
        infos = resolver(host, None)
    except OSError as e:
        raise FetchRefused(f"dns failed: {e}")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global or ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise FetchRefused(f"{host} resolves to non-public {ip}")
    return host


def safe_fetch(url, allowed_hosts, *, max_bytes=3_000_000, timeout=20, max_redirects=3, session=None, resolver=socket.getaddrinfo):
    """回傳 (final_url, status, headers, bytes)。逐跳檢查轉址; 超過大小 → FetchRefused"""
    import requests
    s = session or requests
    cur = url
    for hop in range(max_redirects + 1):
        check_url(cur, allowed_hosts, resolver)
        r = s.get(cur, headers=UA, timeout=timeout, allow_redirects=False, stream=True)
        if r.status_code in (301, 302, 303, 307, 308):
            loc = r.headers.get("Location")
            r.close()
            if not loc: raise FetchRefused("redirect without Location")
            cur = urljoin(cur, loc); continue
        ct = (r.headers.get("Content-Type") or "").lower()
        if ct and not any(t in ct for t in ("text/html", "application/xhtml", "text/plain", "application/json", "text/xml", "application/xml", "application/rss+xml", "application/atom+xml")):
            r.close(); raise FetchRefused(f"content-type {ct}")
        buf = bytearray()
        for chunk in r.iter_content(65536):
            buf += chunk
            if len(buf) > max_bytes:
                r.close(); raise FetchRefused(f"response > {max_bytes} bytes")
        return cur, r.status_code, dict(r.headers), bytes(buf), (r.encoding or r.apparent_encoding or "utf-8")
    raise FetchRefused(f"too many redirects (> {max_redirects})")


# ------------------------------------------------------------------ HTML → 文字 / 時間
META_TIME = [r'property=["\']article:published_time["\'][^>]*content=["\']([^"\']+)', r'content=["\']([^"\']+)["\'][^>]*property=["\']article:published_time',
             r'name=["\']pubdate["\'][^>]*content=["\']([^"\']+)', r'itemprop=["\']datePublished["\'][^>]*content=["\']([^"\']+)',
             r'"datePublished"\s*:\s*"([^"]+)"', r'name=["\']date["\'][^>]*content=["\']([^"\']+)']
META_UPD = [r'property=["\']article:modified_time["\'][^>]*content=["\']([^"\']+)', r'"dateModified"\s*:\s*"([^"]+)"']


def parse_time(s):
    """ISO / 'YYYY-MM-DD HH:MM' / 'YYYY/MM/DD HH:MM' → ISO+08:00 (無時區視為台灣時間); 不能解析 → None"""
    import pandas as pd
    if not s: return None
    try:
        t = pd.Timestamp(str(s).strip().replace("/", "-"))
    except (ValueError, TypeError):
        return None
    if t.tzinfo is None: t = t.tz_localize("Asia/Taipei")
    return t.tz_convert("Asia/Taipei").isoformat()


def html_to_doc(b, encoding="utf-8"):
    h = b.decode(encoding or "utf-8", errors="replace")
    pub = next((m.group(1) for p in META_TIME for m in [re.search(p, h, flags=re.I)] if m), None)
    upd = next((m.group(1) for p in META_UPD for m in [re.search(p, h, flags=re.I)] if m), None)
    title = re.search(r'property=["\']og:title["\'][^>]*content=["\']([^"\']+)', h, flags=re.I) or re.search(r"<title[^>]*>(.*?)</title>", h, flags=re.I | re.S)
    body = re.sub(r"(?is)<(script|style|noscript|svg|header|footer|nav|form|aside)[^>]*>.*?</\1>", " ", h)
    art = re.search(r"(?is)<article[^>]*>(.*?)</article>", body)
    body = art.group(1) if art else body
    text = re.sub(r"(?s)<[^>]+>", " ", body)
    text = re.sub(r"\s+", " ", _html.unescape(text)).strip()
    return dict(title=_html.unescape(title.group(1)).strip()[:300] if title else "", text=text, published_at=parse_time(pub), updated_at=parse_time(upd))


# ------------------------------------------------------------------ 文件存放 (首次看見時間 / 版本)
def save_doc(doc):
    """doc 需含 source_id、content_hash; 已存在同 hash → 保留 first_seen_at; hash 改變 → 記版本 (更正)"""
    os.makedirs(DOCS, exist_ok=True)
    p = os.path.join(DOCS, doc["source_id"] + ".json")
    old = _read_doc(p)
    if old is not None:
        doc["first_seen_at"] = old["first_seen_at"]
        if old["content_hash"] != doc["content_hash"]:
            doc["versions"] = old.get("versions", []) + [dict(content_hash=old["content_hash"], retrieved_at=old["retrieved_at"], text=old["text"][:4000])]
            doc["updated_at"] = doc.get("updated_at") or doc["retrieved_at"]
        else:
            doc["versions"] = old.get("versions", [])
    with open(p + ".tmp", "w", encoding="utf-8") as f: json.dump(doc, f, ensure_ascii=False, indent=1)
    os.replace(p + ".tmp", p)                       # 先寫暫存再換名: 寫到一半當掉不會留下截斷的快照
    return doc


def _read_doc(p):
    """快照不存在或無法解析 (舊版非原子寫入留下的截斷檔) → None, 視同沒有, 重抓時覆寫 (10/24 稽核 B4)"""
    try:
        with open(p, encoding="utf-8") as f: return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, UnicodeDecodeError):
        return None


def load_doc(source_id):
    return _read_doc(os.path.join(DOCS, source_id + ".json"))


def all_docs():
    out = []
    if os.path.isdir(DOCS):
        for f in os.listdir(DOCS):
            if f.endswith(".json") and (d := _read_doc(os.path.join(DOCS, f))) is not None: out.append(d)
    return out


# ------------------------------------------------------------------ 官方清單
def _roc_date(s):
    m = re.findall(r"\d+", str(s or ""))
    if len(m) == 1 and len(m[0]) == 7: return f"{int(m[0][:3]) + 1911:04d}-{m[0][3:5]}-{m[0][5:7]}"
    if len(m) >= 3: return f"{int(m[0]) + 1911:04d}-{int(m[1]):02d}-{int(m[2]):02d}"
    return None


def _roc_time(s):
    s = re.sub(r"\D", "", str(s or ""))
    if not s: return None
    s = s.zfill(6); return f"{s[:2]}:{s[2:4]}:{s[4:6]}"


def normalize_official(feed, row):
    """原始列 → (code, name, published_at, time_precision, title, body)"""
    g = lambda *ks: next((str(row[k]).strip() for k in ks if k in row and row[k] not in (None, "")), "")
    if feed.endswith("_material"):
        code = g("公司代號", "SecuritiesCompanyCode"); name = g("公司名稱", "CompanyName")
        d = _roc_date(g("發言日期")); t = _roc_time(g("發言時間"))
        title = g("主旨 ", "主旨"); body = f"符合條款: {g('符合條款')}; 事實發生日: {_roc_date(g('事實發生日')) or g('事實發生日')}\n{g('說明')}"
        pub, prec = (f"{d}T{t}+08:00", "second") if d and t else ((f"{d}T00:00:00+08:00", "date") if d else (None, "unknown"))
    elif feed.endswith("_disposal"):
        code = g("Code", "SecuritiesCompanyCode"); name = g("Name", "CompanyName"); d = _roc_date(g("Date"))
        title = f"處置有價證券: {g('ReasonsOfDisposition', 'DispositionReasons')} {g('DispositionMeasures')} 期間 {g('DispositionPeriod')}"
        body = g("Detail", "DisposalCondition"); pub, prec = (f"{d}T00:00:00+08:00", "date") if d else (None, "unknown")
    else:
        code = g("Code", "SecuritiesCompanyCode"); name = g("Name", "CompanyName"); d = _roc_date(g("Date"))
        title = f"注意交易資訊: {g('TradingInfoForAttention', 'TradingInformation')}"[:300]; body = title
        pub, prec = (f"{d}T00:00:00+08:00", "date") if d else (None, "unknown")
    return code, name, pub, prec, title, body


def scan_official(*, offline_files=None, session=None):
    """抓 6 份官方清單 → 存原始快照 → 逐筆轉文件。回傳 (docs, coverage)。coverage[feed] = OK / SOURCE_UNAVAILABLE / EMPTY"""
    import requests
    s = session or requests
    docs, cov = [], {}
    stamp = C.now()
    for feed, (url, auth) in OFFICIAL.items():
        try:
            if offline_files is not None:
                b = open(offline_files[feed], "rb").read() if feed in offline_files else None
                if b is None: raise FileNotFoundError(feed)
            else:
                r = s.get(url, headers=UA, timeout=30)
                if r.status_code != 200: raise RuntimeError(f"HTTP {r.status_code}")
                b = r.content
            rows = json.loads(b.decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            cov[feed] = f"SOURCE_UNAVAILABLE: {type(e).__name__}: {str(e)[:120]}"; continue
        d = os.path.join(RAW, feed); os.makedirs(d, exist_ok=True)
        snap = os.path.join(d, stamp.strftime("%Y%m%dT%H%M%S") + ".json")
        open(snap, "wb").write(b)
        json.dump(dict(feed=feed, url=url, retrieved_at=stamp.isoformat(), sha256=sha(b), rows=len(rows)), open(snap + ".meta.json", "w", encoding="utf-8"), ensure_ascii=False)
        n = 0
        for row in rows:
            code, name, pub, prec, title, body = normalize_official(feed, row)
            if not code: continue
            text = f"{name}({code}) {title}\n{body}"
            sid = "E" + sha(f"{feed}|{code}|{pub}|{title}")[:12]
            doc = dict(source_id=sid, canonical_url=url, publisher=feed, authority=auth, source_type="primary_official", feed=feed,
                       published_at=pub, time_precision=prec, first_seen_at=stamp.isoformat(), retrieved_at=stamp.isoformat(),
                       updated_at=None, content_hash=sha(text), snapshot=os.path.relpath(snap, C.RV), codes=[code], company=name,
                       title=title[:300], text=text, coverage="full")
            docs.append(save_doc(doc)); n += 1
        cov[feed] = "OK" if n else "EMPTY"
    return docs, cov


def fetch_news(url, *, cfg=None, session=None, resolver=socket.getaddrinfo):
    """受控抓取新聞 → 文件 (未綁定公司; 由 evidence 依內文比對公司)。拒絕 → FetchRefused"""
    cfg = cfg or C.load()
    hosts = set(cfg["news_hosts"]) | set(cfg["primary_hosts"]) | set(cfg.get("list_hosts", []))
    lim = cfg["limits"]
    final, status, hdr, b, enc = safe_fetch(url, hosts, max_bytes=lim["max_fetch_bytes"], timeout=lim["fetch_timeout_s"],
                                            max_redirects=lim["max_redirects"], session=session, resolver=resolver)
    if status != 200: raise FetchRefused(f"HTTP {status}")
    host = urlsplit(final).hostname.lower()
    d = html_to_doc(b, enc)
    stamp = C.now()
    cu = canonical(final)
    snapd = os.path.join(RAW, "news", host); os.makedirs(snapd, exist_ok=True)
    snap = os.path.join(snapd, sha(cu)[:16] + "_" + stamp.strftime("%Y%m%dT%H%M%S") + ".html")
    open(snap, "wb").write(b)
    primary = host in cfg["primary_hosts"]
    doc = dict(source_id="N" + sha(cu)[:12], canonical_url=cu, publisher=(cfg["primary_hosts"] if primary else cfg["news_hosts"]).get(host, host),
               authority="media" if not primary else "other", source_type="primary_official" if primary else "news", host=host,
               published_at=d["published_at"], time_precision="second" if d["published_at"] else "unknown",
               first_seen_at=stamp.isoformat(), retrieved_at=stamp.isoformat(), updated_at=d["updated_at"], content_hash=sha(d["text"]),
               snapshot=os.path.relpath(snap, C.RV), codes=[], title=d["title"], text=d["text"][:60000],
               coverage="full" if len(d["text"]) >= 400 else "partial_or_paywalled")
    return save_doc(doc)

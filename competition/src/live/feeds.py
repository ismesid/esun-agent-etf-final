"""
賽中每日資料源 (Phase 6.3)。只用交易所與主管機關公開資料:
  TWSE MI_INDEX (上市日收盤價量)       TPEx dailyQuotes (上櫃日收盤價量 + 次日參考/漲停/跌停價)
  TWSE BWIBBU_d (上市殖利率/PE/PB)     TPEx peQryDate (上櫃殖利率/PE/PB)
  TWSE MI_QFIIS (上市外資持股比率)     TPEx insti/qfii (上櫃外資持股比率)
  TWSE TWT48U (上市除權息預告)         TPEx bulletin/exDailyQ (上櫃除權息預告)
  TWSE OpenAPI t187ap05_L、TPEx OpenAPI mopsfin_t187ap05_O (月營收; 只有最新一期 → 每日快照, key = 抓取日)
  TWSE announcement/notice、punish     TPEx bulletin/attention、disposal (注意／處置公告; key = d; 只寫進 D-Plan 文字)
  (2026-10-20 起不再抓 mopsov.twse.com.tw: robots.txt 禁止全站抓取, D4-1)
每次抓取的原始內容存 data_live/raw/<source>/<key>.raw, 旁邊 .meta.json 記 url、fetched_at(+08:00)、sha256、content_as_of。
offline=True 只讀快取 (重跑/測試可重現); 快取不存在 → FeedMissing。只有最新一期的來源 (LATEST_ONLY) 只能抓 key = 今天。
"""
from __future__ import annotations
import datetime as dt, hashlib, io, json, os, re, time
import numpy as np, pandas as pd

RV = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(RV, "data_live", "raw")
TZ = dt.timezone(dt.timedelta(hours=8))
UA = {"User-Agent": "Mozilla/5.0 (research; esun remediation_v1)"}


class FeedMissing(RuntimeError):
    pass


class FeedError(RuntimeError):
    pass


def now_tw():
    return dt.datetime.now(TZ).replace(microsecond=0)


def _roc(d):          # 2026-10-16 → 115/10/16
    d = pd.Timestamp(d); return f"{d.year - 1911}/{d.month:02d}/{d.day:02d}"


def _num(x):
    if x is None: return np.nan
    s = str(x).replace(",", "").replace("%", "").strip()
    s = re.sub(r"<[^>]+>", "", s)
    if s in ("", "--", "-", "---", "N/A", "除權息", "X"): return np.nan
    try: return float(s)
    except ValueError: return np.nan


URLS = {
    "twse_quotes": lambda d: f"https://www.twse.com.tw/exchangeReport/MI_INDEX?response=json&date={pd.Timestamp(d):%Y%m%d}&type=ALLBUT0999",
    "tpex_quotes": lambda d: f"https://www.tpex.org.tw/www/zh-tw/afterTrading/dailyQuotes?date={pd.Timestamp(d):%Y/%m/%d}&response=json",
    "twse_bwibbu": lambda d: f"https://www.twse.com.tw/exchangeReport/BWIBBU_d?response=json&date={pd.Timestamp(d):%Y%m%d}&selectType=ALL",
    "tpex_pe": lambda d: f"https://www.tpex.org.tw/www/zh-tw/afterTrading/peQryDate?date={pd.Timestamp(d):%Y/%m/%d}&response=json",
    "twse_qfiis": lambda d: f"https://www.twse.com.tw/fund/MI_QFIIS?response=json&date={pd.Timestamp(d):%Y%m%d}&selectType=ALLBUT0999",
    "tpex_qfii": lambda d: f"https://www.tpex.org.tw/www/zh-tw/insti/qfii?date={pd.Timestamp(d):%Y/%m/%d}&response=json",
    "twse_exright": lambda d: f"https://www.twse.com.tw/exchangeReport/TWT48U?response=json&strDate={pd.Timestamp(d):%Y%m%d}&endDate={pd.Timestamp(d) + pd.Timedelta(days=45):%Y%m%d}",
    "tpex_exright": lambda d: f"https://www.tpex.org.tw/www/zh-tw/bulletin/exDailyQ?startDate={pd.Timestamp(d):%Y/%m/%d}&endDate={pd.Timestamp(d) + pd.Timedelta(days=45):%Y/%m/%d}&response=json",
    "twse_rev": lambda d: "https://openapi.twse.com.tw/v1/opendata/t187ap05_L",
    "tpex_rev": lambda d: "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap05_O",
    "twse_notice": lambda d: f"https://www.twse.com.tw/announcement/notice?response=json&startDate={_flag_from(d):%Y%m%d}&endDate={pd.Timestamp(d):%Y%m%d}",
    "twse_disposal": lambda d: f"https://www.twse.com.tw/announcement/punish?response=json&startDate={pd.Timestamp(d):%Y%m%d}&endDate={_flag_to(d):%Y%m%d}",
    "tpex_notice": lambda d: f"https://www.tpex.org.tw/www/zh-tw/bulletin/attention?startDate={_flag_from(d):%Y/%m/%d}&endDate={pd.Timestamp(d):%Y/%m/%d}&response=json",
    "tpex_disposal": lambda d: f"https://www.tpex.org.tw/www/zh-tw/bulletin/disposal?startDate={pd.Timestamp(d):%Y/%m/%d}&endDate={_flag_to(d):%Y/%m/%d}&response=json",
}
AUTHORITY = {"twse_quotes": "twse", "twse_bwibbu": "twse", "twse_qfiis": "twse", "twse_exright": "twse",
             "tpex_quotes": "tpex", "tpex_pe": "tpex", "tpex_qfii": "tpex", "tpex_exright": "tpex",
             "twse_rev": "twse", "tpex_rev": "tpex",
             "twse_notice": "twse", "twse_disposal": "twse", "tpex_notice": "tpex", "tpex_disposal": "tpex"}
FLAG_LOOKBACK_DAYS = 31    # 注意: 依公告日查 [d − 31 日, d], 涵蓋 d 往前 5 個交易日 (含長假)
FLAG_AHEAD_DAYS = 14       # 處置: 兩站依「處置期間與查詢區間重疊」篩選 (10/21 實測), 查 [d, d + 14 日] 才含 d 日公布、T 日起的處置;
                           #       d 之後才公布的由 flags.exchange_flags 依公告日 ≤ d 濾掉


def _flag_from(d):
    return pd.Timestamp(d) - pd.Timedelta(days=FLAG_LOOKBACK_DAYS)


def _flag_to(d):
    return pd.Timestamp(d) + pd.Timedelta(days=FLAG_AHEAD_DAYS)
LATEST_ONLY = {"twse_rev", "tpex_rev"}         # 只回傳最新一期: 用今天的回應當過去日期的快照 = 前視


def fetch(source, key, *, offline=False, refresh=False, session=None, sleep=1.5):
    """回傳 (bytes, meta)。key = 日期 (YYYY-MM-DD) 或 月份 (YYYY-MM)"""
    d = os.path.join(RAW, source); os.makedirs(d, exist_ok=True)
    p, pm = os.path.join(d, f"{key}.raw"), os.path.join(d, f"{key}.meta.json")
    if os.path.exists(p) and os.path.exists(pm) and not refresh:
        b = open(p, "rb").read(); meta = json.load(open(pm, encoding="utf-8"))
        if hashlib.sha256(b).hexdigest() != meta["sha256"]:
            raise FeedError(f"cache hash mismatch {source}/{key}")
        return b, meta
    if offline:
        raise FeedMissing(f"{source}/{key} not cached (offline)")
    if source in LATEST_ONLY and key != now_tw().strftime("%Y-%m-%d"):
        raise FeedMissing(f"{source}/{key}: 只有最新一期的來源, 只能抓今天 ({now_tw():%Y-%m-%d}) 的快照")
    import requests
    url = URLS[source](key); s = session or requests
    for attempt in range(3):
        try:
            r = s.get(url, headers=UA, timeout=30)
            if r.status_code == 200 and len(r.content) > 50: break
        except Exception as e:  # noqa: BLE001
            err = e
        time.sleep(2 * (attempt + 1))
    else:
        raise FeedError(f"fetch failed {source}/{key}: {url}")
    b = r.content
    # 稽核 #4: 先解析成功 (且非空表) 才寫入快取; 查無資料、限流頁、空表一律拒收, 既有快取保持不動
    kept = " (kept cached copy)" if os.path.exists(p) else ""
    try:
        if len(PARSERS[source](b)) == 0: raise FeedMissing("parsed 0 rows")
    except FeedMissing as e:
        raise FeedMissing(f"rejected response {source}/{key}: {e}{kept}") from e
    except Exception as e:  # noqa: BLE001
        raise FeedError(f"rejected response {source}/{key}: {type(e).__name__}: {e}{kept}") from e
    meta = dict(source=source, key=key, url=url, authority=AUTHORITY[source], fetched_at=now_tw().isoformat(),
                sha256=hashlib.sha256(b).hexdigest(), bytes=len(b))
    open(p, "wb").write(b); json.dump(meta, open(pm, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    time.sleep(sleep)
    return b, meta


def _json(b):
    j = json.loads(b.decode("utf-8"))
    st = str(j.get("stat", "")).lower()
    if st not in ("ok", "ok."):
        raise FeedMissing(f"no data: stat={j.get('stat')}")
    return j


def _table(j, must):
    for t in j.get("tables", []):
        f = t.get("fields") or []
        if all(any(m in x for x in f) for m in must) and t.get("data"):
            return f, t["data"]
    if j.get("fields") and j.get("data") and all(any(m in x for x in j["fields"]) for m in must):
        return j["fields"], j["data"]
    raise FeedMissing(f"table with {must} not found")


def _col(fields, name):
    for k, f in enumerate(fields):
        if name in re.sub(r"\s|<br>", "", f): return k
    raise FeedError(f"field {name} not in {fields}")


# ------------------------------------------------------------------ parsers (bytes → DataFrame indexed by code)
def parse_twse_quotes(b):
    f, rows = _table(_json(b), ["證券代號", "收盤價"])
    c = {k: _col(f, k) for k in ("證券代號", "成交股數", "成交金額", "開盤價", "最高價", "最低價", "收盤價")}
    D = pd.DataFrame([{k: (r[i] if k == "證券代號" else _num(r[i])) for k, i in c.items()} for r in rows])
    D.columns = ["code", "volume", "value", "open", "high", "low", "close"]
    D["vwap"] = (D.value / D.volume).where(D.volume > 0)
    return D.set_index("code")


def parse_tpex_quotes(b):
    f, rows = _table(_json(b), ["代號", "收盤"])
    def ci(*names):
        for n in names:
            try: return _col(f, n)
            except FeedError: pass
        raise FeedError(f"{names} not in {f}")
    idx = dict(code=ci("代號"), close=ci("收盤"), open=ci("開盤"), high=ci("最高"), low=ci("最低"), avg=ci("均價"),
               volume=ci("成交股數"), value=ci("成交金額"), issued=ci("發行股數"), next_ref=ci("次日參考價", "參考價"),
               next_up=ci("次日漲停價", "漲停價"), next_dn=ci("次日跌停價", "跌停價"))
    D = pd.DataFrame([{k: (r[i].strip() if k == "code" else _num(r[i])) for k, i in idx.items()} for r in rows])
    D["vwap"] = (D.value / D.volume).where(D.volume > 0)
    return D.set_index("code")


def parse_twse_bwibbu(b):
    j = _json(b); f, rows = j["fields"], j["data"]
    c, y, pe, pb = _col(f, "證券代號"), _col(f, "殖利率"), _col(f, "本益比"), _col(f, "股價淨值比")
    return pd.DataFrame({"code": [r[c] for r in rows], "dy": [_num(r[y]) for r in rows], "pe": [_num(r[pe]) for r in rows],
                         "pb": [_num(r[pb]) for r in rows]}).set_index("code")


def parse_tpex_pe(b):
    f, rows = _table(_json(b), ["股票代號", "殖利率"])
    c, y, pe, pb = _col(f, "股票代號"), _col(f, "殖利率"), _col(f, "本益比"), _col(f, "股價淨值比")
    return pd.DataFrame({"code": [r[c].strip() for r in rows], "dy": [_num(r[y]) for r in rows], "pe": [_num(r[pe]) for r in rows],
                         "pb": [_num(r[pb]) for r in rows]}).set_index("code")


def parse_twse_qfiis(b):
    j = _json(b); f, rows = j["fields"], j["data"]
    c, sh, r_ = _col(f, "證券代號"), _col(f, "發行股數"), _col(f, "全體外資及陸資持股比率")
    return pd.DataFrame({"code": [r[c].strip() for r in rows], "issued": [_num(r[sh]) for r in rows], "f_hold": [_num(r[r_]) for r in rows]}).set_index("code")


def parse_tpex_qfii(b):
    f, rows = _table(_json(b), ["代號", "發行股數"])
    c, sh = _col(f, "代號"), _col(f, "發行股數")
    r_ = next(k for k, x in enumerate(f) if "持股比率" in x and "尚可" not in x)
    return pd.DataFrame({"code": [r[c].strip() for r in rows], "issued": [_num(r[sh]) for r in rows], "f_hold": [_num(r[r_]) for r in rows]}).set_index("code")


def _roc_to_date(s):
    m = re.findall(r"\d+", str(s))
    return pd.Timestamp(int(m[0]) + 1911, int(m[1]), int(m[2])) if len(m) >= 3 else pd.NaT


def parse_twse_exright(b):
    j = _json(b); f, rows = j["fields"], j["data"]
    d, c, cash, stk = _col(f, "除權除息日期"), _col(f, "股票代號"), _col(f, "現金股利"), _col(f, "無償配股率")
    return pd.DataFrame({"ex_date": [_roc_to_date(r[d]) for r in rows], "code": [r[c].strip() for r in rows],
                         "cash": [_num(r[cash]) for r in rows], "stock_ratio": [_num(r[stk]) for r in rows]})


def parse_tpex_exright(b):
    f, rows = _table(_json(b), ["代號", "現金股利"])
    d, c, cash, ref = _col(f, "除權息日期"), _col(f, "代號"), _col(f, "現金股利"), _col(f, "除權息參考價")
    stk = next((k for k, x in enumerate(f) if "無償配股" in x), None)
    return pd.DataFrame({"ex_date": [_roc_to_date(r[d]) for r in rows], "code": [r[c].strip() for r in rows],
                         "cash": [_num(r[cash]) for r in rows],
                         "stock_ratio": [(_num(r[stk]) / 1000 if stk is not None else np.nan) for r in rows],
                         "ref_price": [_num(r[ref]) for r in rows]})


def parse_openapi_revenue(b):
    """TWSE t187ap05_L / TPEx mopsfin_t187ap05_O (JSON list) → code, ym (月初), rev (千元), rev_last_year, yoy (%)"""
    rows = []
    for r in json.loads(b.decode("utf-8-sig")):
        code, ym = str(r.get("公司代號", "")).strip(), str(r.get("資料年月", "")).strip()
        if not (re.fullmatch(r"\d{4}", code) and re.fullmatch(r"\d{4,5}", ym)): continue
        rev, ly = _num(r.get("營業收入-當月營收")), _num(r.get("營業收入-去年當月營收"))   # 年增率直接計算 (同 TEJ 單月營收成長率)
        rows.append(dict(code=code, ym=pd.Timestamp(int(ym[:-2]) + 1911, int(ym[-2:]), 1), rev=rev, rev_last_year=ly,
                         yoy=(rev / ly - 1) * 100 if ly and ly > 0 else np.nan))
    if not rows: raise FeedMissing("no revenue rows")
    return pd.DataFrame(rows).drop_duplicates("code").set_index("code")


FLAG_COLS = ["code", "name", "market", "kind", "announce_date", "disp_start", "disp_end", "n_cum", "info"]


def _col_any(fields, *names):
    for n in names:
        try: return _col(fields, n)
        except FeedError: pass
    raise FeedError(f"{names} not in {fields}")


def _roc_span(s):     # '115/10/20～115/10/27'、'115/10/21~115/10/28' → (起, 迄)
    d = re.findall(r"\d{2,3}[./]\d{1,2}[./]\d{1,2}", str(s))
    return (_roc_to_date(d[0]), _roc_to_date(d[1])) if len(d) >= 2 else (pd.NaT, pd.NaT)


def parse_flags(b, market, kind):
    """證交所 notice/punish、櫃買 attention/disposal → 一列一則公告 (FLAG_COLS)。日期解析不出來 → FeedError (不默默漏掉公告)"""
    f, rows = _table(_json(b), ["證券代號"])
    c, nm, cum = _col(f, "證券代號"), _col(f, "證券名稱"), _col(f, "累計")
    if kind == "notice":
        d, why = _col(f, "日期"), _col(f, "注意交易資訊")
    else:
        d, why, act, span = _col(f, "公布日期"), _col_any(f, "處置條件", "處置原因"), _col(f, "處置措施"), _col_any(f, "處置起迄時間", "處置起訖時間")
    out = []
    for r in rows:
        if not str(r[c]).strip(): continue          # 櫃買「本日無處置資料」佔位列: 沒有代號
        s, e = _roc_span(r[span]) if kind == "disposal" else (pd.NaT, pd.NaT)
        info = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(r[why]))).strip() + (f", {str(r[act]).strip()}" if kind == "disposal" else "")
        out.append(dict(code=str(r[c]).strip(), name=re.sub(r"\([^)]*\)", "", str(r[nm])).strip(), market=market, kind=kind,
                        announce_date=_roc_to_date(r[d]), disp_start=s, disp_end=e, n_cum=str(r[cum]).strip(), info=info[:200]))
    D = pd.DataFrame(out, columns=FLAG_COLS)
    if D.announce_date.isna().any() or (kind == "disposal" and (D.disp_start.isna() | D.disp_end.isna()).any()):
        raise FeedError(f"unparsed dates in {market} {kind}")
    return D


PARSERS = {"twse_quotes": parse_twse_quotes, "tpex_quotes": parse_tpex_quotes, "twse_bwibbu": parse_twse_bwibbu,
           "tpex_pe": parse_tpex_pe, "twse_qfiis": parse_twse_qfiis, "tpex_qfii": parse_tpex_qfii,
           "twse_exright": parse_twse_exright, "tpex_exright": parse_tpex_exright,
           "twse_rev": parse_openapi_revenue, "tpex_rev": parse_openapi_revenue,
           "twse_notice": lambda b: parse_flags(b, "twse", "notice"), "twse_disposal": lambda b: parse_flags(b, "twse", "disposal"),
           "tpex_notice": lambda b: parse_flags(b, "tpex", "notice"), "tpex_disposal": lambda b: parse_flags(b, "tpex", "disposal")}


def get(source, key, **kw):
    b, meta = fetch(source, key, **kw)
    return PARSERS[source](b), meta

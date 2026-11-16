"""Taiwan data for graph nodes outside the 150: prices, ex-rights reference prices, monthly revenue."""
from __future__ import annotations

import hashlib
import io
import json
import re
import time
from pathlib import Path

import pandas as pd
import requests

from .joyce import FinMindProvider, HttpClient, MonthlyRevenueProvider, ProviderError, TickerBook, TPExProvider, TWSEProvider


def tw_trading_days(start, end, client: HttpClient) -> pd.DatetimeIndex:
    """Taiwan trading days from TWSE FMTQIK (daily market summary, from 1990, one request per month). The
    official holiday table only starts in 2021 and misses typhoon closures (research/29)."""
    days = []
    for m in pd.period_range(pd.Timestamp(start), pd.Timestamp(end), freq="M"):
        p, _, _ = client.get("https://www.twse.com.tw/exchangeReport/FMTQIK",
                             dict(response="json", date=m.start_time.strftime("%Y%m%d")))
        if p.get("stat") == "OK":
            days += [_roc_date(r[0].strip()) for r in p.get("data", [])]
    d = pd.DatetimeIndex(sorted(set(days)))
    return d[(d >= pd.Timestamp(start)) & (d <= pd.Timestamp(end))]


def tw_daily(days, tickers, client: HttpClient, field: str = "close") -> pd.DataFrame:
    """One field of the data layer's price rows (unadjusted close, or vwap = turnover / volume), wide
    (trading date x ticker), from the full-market TWSE and TPEx snapshots; tickers=None keeps every row.
    Days without any rows (weekends, holidays) are not trading days and are dropped."""
    want = None if tickers is None else set(tickers)
    rows = []
    for d in pd.DatetimeIndex(days).strftime("%Y-%m-%d"):
        for p in (TWSEProvider(client), TPExProvider(client)):
            rows += [(r["trade_date"], r["ticker"], r[field]) for r in p.snapshot(d) if want is None or r["ticker"] in want]
    df = pd.DataFrame(rows, columns=["date", "ticker", field])
    df["date"] = pd.to_datetime(df["date"])
    # TPEx wrote untraded rows as 0.00 in 2008-2010 (later "---"), and averages as -1.00: not prices
    df[field] = pd.to_numeric(df[field], errors="coerce").where(lambda v: v > 0)
    out = df.pivot_table(index="date", columns="ticker", values=field, aggfunc="last", dropna=False)
    return out if want is None else out.reindex(columns=sorted(want))


def tw_closes(days, tickers, client: HttpClient) -> pd.DataFrame:
    return tw_daily(days, tickers, client, "close")


def _roc_date(s: str) -> pd.Timestamp:
    digits = [int(x) for x in s.replace("年", "/").replace("月", "/").replace("日", "").split("/")]
    return pd.Timestamp(digits[0] + 1911, digits[1], digits[2])


def tw_ex_rights(start, end, client: HttpClient) -> pd.DataFrame:
    """Ex-rights/ex-dividend reference prices, long (date, ticker, ref), from the exchanges' result tables
    (TWSE TWT49U, TPEx exDailyQ), one request per calendar year (TWSE times out on multi-year ranges).
    Neither table covers capital reductions."""
    rows = []
    for y in range(pd.Timestamp(start).year, pd.Timestamp(end).year + 1):
        a = max(pd.Timestamp(start), pd.Timestamp(y, 1, 1))
        b = min(pd.Timestamp(end), pd.Timestamp(y, 12, 31))
        p, _, _ = client.get("https://www.twse.com.tw/exchangeReport/TWT49U",
                             dict(response="json", startDate=a.strftime("%Y%m%d"), endDate=b.strftime("%Y%m%d")))
        if p.get("stat") == "OK":
            f = p["fields"]
            rows += [(_roc_date(r[f.index("資料日期")]), r[f.index("股票代號")].strip(), r[f.index("除權息參考價")])
                     for r in p.get("data", [])]
        elif "沒有符合" not in str(p.get("stat")):
            raise ProviderError("TWSE TWT49U unexpected status")
        p, _, _ = client.get("https://www.tpex.org.tw/www/zh-tw/bulletin/exDailyQ",
                             dict(startDate=a.strftime("%Y/%m/%d"), endDate=b.strftime("%Y/%m/%d"), response="json"))
        for t in p.get("tables", []):
            f = t.get("fields", [])
            if "除權息參考價" in f:
                rows += [(_roc_date(r[f.index("除權息日期")]), r[f.index("代號")].strip(), r[f.index("除權息參考價")])
                         for r in t.get("data", [])]
    df = pd.DataFrame(rows, columns=["date", "ticker", "ref"])
    df["ref"] = pd.to_numeric(df["ref"].astype(str).str.replace(",", ""), errors="coerce")
    return df.dropna(subset=["ref"])


def _roc_compact(s: str) -> pd.Timestamp:
    """'970102' or '1010301' (ROC year, month, day without separators)."""
    s = s.strip()
    return pd.Timestamp(int(s[:-4]) + 1911, int(s[-4:-2]), int(s[-2:]))


def tw_return_indices(start, end, client: HttpClient) -> pd.DataFrame:
    """Official total-return indices, wide (date x TWSE/TPEx): TWSE MFI94U (from 2003) and TPEx indexInfo/ROE
    (from 2006), one request per month each. Total-return, to match the dividend-adjusted stock returns."""
    rows = []
    for m in pd.period_range(pd.Timestamp(start), pd.Timestamp(end), freq="M"):
        p, _, _ = client.get("https://www.twse.com.tw/indicesReport/MFI94U",
                             dict(response="json", date=m.start_time.strftime("%Y%m%d")))
        if p.get("stat") == "OK":
            rows += [(_roc_date(r[0].strip()), "TWSE", r[1]) for r in p.get("data", [])]
        p, _, _ = client.get("https://www.tpex.org.tw/www/zh-tw/indexInfo/ROE",
                             dict(date=m.start_time.strftime("%Y/%m/%d"), response="json"))
        for t in p.get("tables", []):
            col = next((k for k, c in enumerate(t.get("fields", [])) if "報酬指數" in c), None)
            if col is not None:
                rows += [(_roc_compact(r[0]), "TPEx", r[col]) for r in t.get("data", [])]
    df = pd.DataFrame(rows, columns=["date", "index", "value"])
    df["value"] = pd.to_numeric(df["value"].astype(str).str.replace(",", ""), errors="coerce")
    out = df.pivot_table(index="date", columns="index", values="value", aggfunc="last")
    return out.loc[pd.Timestamp(start):pd.Timestamp(end)]


def tw_shares(days, client: HttpClient) -> pd.DataFrame:
    """Shares outstanding of every listed stock on the given days, wide (date x ticker): TWSE MI_QFIIS
    (from 2004) and the 發行股數 column of the TPEx daily quotes (same request as the data layer's snapshot,
    so it is read from cache). TWSE share counts lag ex-rights dates by weeks (research/29)."""
    rows = []
    for d in pd.DatetimeIndex(days):
        p, _, _ = client.get("https://www.twse.com.tw/fund/MI_QFIIS",
                             dict(date=d.strftime("%Y%m%d"), selectType="ALLBUT0999", response="json"))
        if p.get("stat") == "OK" and p.get("data"):
            f = p["fields"]
            rows += [(d, r[f.index("證券代號")].strip(), r[f.index("發行股數")]) for r in p["data"]]
        p, _, _ = client.get("https://www.tpex.org.tw/www/zh-tw/afterTrading/dailyQuotes",
                             dict(date=d.strftime("%Y/%m/%d"), response="json", id=""))
        for t in p.get("tables") or []:  # the second table holds 管理股票, not in the first
            f = t.get("fields", [])
            if "發行股數" in f and "代號" in f:
                rows += [(d, r[f.index("代號")].strip(), r[f.index("發行股數")]) for r in t.get("data", [])]
    df = pd.DataFrame(rows, columns=["date", "ticker", "shares"])
    df["shares"] = pd.to_numeric(df["shares"].astype(str).str.replace(",", ""), errors="coerce")
    return df.pivot_table(index="date", columns="ticker", values="shares", aggfunc="last")


def tw_monthly_revenue(markets: dict[str, str], start, end, client: HttpClient) -> pd.DataFrame:
    """Monthly revenue (TWD) through the data layer's FinMind provider; long (node, period, revenue).
    FinMindProvider refuses to run unless FINMIND_ENABLED=1 is set by the caller."""
    rp = MonthlyRevenueProvider(FinMindProvider(client, TickerBook(markets)))
    rows = []
    for t in markets:
        rows += [(t, pd.Period(year=r["revenue_year"], month=r["revenue_month"], freq="M"), r["monthly_revenue"])
                 for r in rp.get_monthly_revenue(t, str(start), str(end))]
    return pd.DataFrame(rows, columns=["node", "period", "revenue"])


class HtmlArchive:
    """GET with an immutable on-disk copy keyed by URL (same idea as the data layer's HttpClient, which only
    handles JSON). Sequential, at most one request per `interval` seconds."""

    def __init__(self, raw_dir: Path, interval: float = 7.0):
        self.raw_dir, self.interval, self.last = Path(raw_dir), interval, 0.0
        self.raw_dir.mkdir(parents=True, exist_ok=True)

    def get(self, url: str) -> bytes:
        path = self.raw_dir / (hashlib.sha256(url.encode()).hexdigest() + ".html")
        if path.exists():
            return path.read_bytes()
        time.sleep(max(0.0, self.interval - (time.monotonic() - self.last)))
        self.last = time.monotonic()
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        path.write_bytes(r.content)
        path.with_suffix(".json").write_text(json.dumps({"url": url, "fetched_at": pd.Timestamp.now(tz="Asia/Taipei")
                                                         .isoformat()}), encoding="utf-8")
        return r.content


def parse_mops_revenue(html: bytes, period: pd.Period) -> pd.DataFrame:
    """MOPS monthly revenue summary page (t21sc03; one table per industry), revenue in thousand TWD.
    Returns long (code, name, period, revenue) in TWD. 2008-2011 pages list some companies twice (same
    numbers): kept once. A "查無資料" page has no table and gives an empty frame.
    Revenue is standalone up to 2012-12 and consolidated from 2013-01, so growth across that month is not
    comparable (research/raw/29_data_sources/3)."""
    try:
        tables = pd.read_html(io.StringIO(html.decode("cp950", errors="replace")))
    except (ValueError, ImportError):
        return pd.DataFrame(columns=["code", "name", "period", "revenue"])
    rows = []
    for t in tables:
        cols = [" ".join(map(str, c)) if isinstance(c, tuple) else str(c) for c in t.columns]
        code = next((i for i, c in enumerate(cols) if "公司 代號" in c or "公司代號" in c), None)
        rev = next((i for i, c in enumerate(cols) if "當月營收" in c and "累計" not in c), None)
        if code is None or rev is None:
            continue
        for r in t.itertuples(index=False):
            c = str(r[code]).strip()
            if re.fullmatch(r"[0-9A-Z]{4,6}", c):
                rows.append((c, str(r[code + 1]).strip(), period, r[rev]))
    df = pd.DataFrame(rows, columns=["code", "name", "period", "revenue"])
    df["revenue"] = pd.to_numeric(df["revenue"].astype(str).str.replace(",", ""), errors="coerce") * 1000
    return df.dropna(subset=["revenue"]).drop_duplicates(["code", "period"]).reset_index(drop=True)


def mops_revenue(kind: str, start, end, archive: HtmlArchive) -> pd.DataFrame:
    """kind: 'sii', 'otc', 'rotc' (興櫃) or 'pub' (公開發行). One page per month. The page without a suffix
    lists domestic and foreign (KY) companies; '_0' would be domestic only and is missing before mid-2009."""
    out = []
    for p in pd.period_range(pd.Timestamp(start), pd.Timestamp(end), freq="M"):
        url = f"https://mopsov.twse.com.tw/nas/t21/{kind}/t21sc03_{p.year - 1911}_{p.month}.html"
        out.append(parse_mops_revenue(archive.get(url), p))
    return pd.concat(out, ignore_index=True)

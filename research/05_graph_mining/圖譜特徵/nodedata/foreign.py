"""Foreign data for graph nodes: daily prices from Yahoo's chart API, quarterly revenue from SEC XBRL."""
from __future__ import annotations

import pandas as pd

from .joyce import HttpClient, ProviderError

YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/"
REVENUE_TAGS = {"us-gaap": ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
                            "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet"),
                 # foreign private issuers filing IFRS (20-F, quarterly 6-K XBRL), e.g. GFS, Shell, TotalEnergies
                 "ifrs-full": ("Revenue", "RevenueFromContractsWithCustomers")}


def yahoo_daily(symbol: str, start, end, client: HttpClient) -> pd.DataFrame:
    """Daily close and adjusted close indexed by the exchange's local trading date; attrs: timezone, currency."""
    t0 = int(pd.Timestamp(start, tz="UTC").timestamp())
    t1 = int((pd.Timestamp(end, tz="UTC") + pd.Timedelta(days=1)).timestamp())
    p, _, _ = client.get(YAHOO + symbol, dict(period1=t0, period2=t1, interval="1d", events="div,split"),
                         {"User-Agent": "Mozilla/5.0"})
    res = (p.get("chart") or {}).get("result")
    if not res:
        raise ProviderError(f"Yahoo returned no data for {symbol}")
    res = res[0]
    if res["meta"].get("symbol") != symbol:
        raise ProviderError("Yahoo symbol mismatch")
    tz = res["meta"]["exchangeTimezoneName"]
    q = (res.get("indicators", {}).get("quote") or [{}])[0]
    if not res.get("timestamp") or "close" not in q:
        raise ProviderError(f"Yahoo has no prices for {symbol} in {start}..{end}")
    days = pd.to_datetime(res["timestamp"], unit="s", utc=True).tz_convert(tz).normalize().tz_localize(None)
    adj = res["indicators"].get("adjclose", [{}])[0].get("adjclose", q["close"])
    df = pd.DataFrame({"close": q["close"], "adjclose": adj}, index=days, dtype=float)
    df = df[~df.index.duplicated(keep="last")].dropna(how="all")
    df.attrs.update(timezone=tz, currency=res["meta"].get("currency"))
    return df


FINMIND_FOREIGN = {"": "USStockPrice", ".T": "JapanStockPrice"}  # FinMind's free foreign price datasets


def finmind_daily(symbol: str, start, end, client: HttpClient) -> pd.DataFrame:
    """Backup for symbols whose history Yahoo no longer serves (e.g. QRVO after its merger), through the data
    layer's FinMind provider. US symbols as on Yahoo; Japanese ones with the .T suffix, as FinMind uses."""
    from .joyce import FinMindProvider, TickerBook

    sfx = "." + symbol.rsplit(".", 1)[1] if "." in symbol else ""
    data, _, _ = FinMindProvider(client, TickerBook({symbol: "foreign"})).fetch(
        FINMIND_FOREIGN[sfx], symbol, str(pd.Timestamp(start).date()), str(pd.Timestamp(end).date()))
    df = pd.DataFrame({"close": [r["Close"] for r in data], "adjclose": [r["Adj_Close"] for r in data]},
                      index=pd.to_datetime([r["date"] for r in data]), dtype=float)
    return df[~df.index.duplicated(keep="last")].sort_index()


def sec_quarterly_revenue(cik: str, client: HttpClient, user_agent: str) -> pd.DataFrame:
    """Quarterly revenue of an SEC filer, long (period_end, revenue, filed), in the currency the filer reports
    most (USD for US GAAP filers; e.g. EUR for an IFRS filer) - surprises are ratios, so only consistency matters.

    A quarter is a fact spanning 80-100 days; the fourth quarter is the fiscal-year fact minus the three
    quarters inside it, dated by the annual filing. Each period keeps its first filing date, i.e. when the
    market could first know it."""
    p, _, _ = client.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(cik):010d}.json", {},
                         {"User-Agent": user_agent})
    by_unit: dict = {}
    for ns, tags in REVENUE_TAGS.items():
        for tag in tags:
            for unit, xs in p.get("facts", {}).get(ns, {}).get(tag, {}).get("units", {}).items():
                by_unit.setdefault(unit, []).extend(
                    (pd.Timestamp(x["start"]), pd.Timestamp(x["end"]), float(x["val"]), pd.Timestamp(x["filed"]))
                    for x in xs if "start" in x)
    facts = max(by_unit.values(), key=len) if by_unit else []
    f = pd.DataFrame(facts, columns=["start", "end", "val", "filed"])
    if f.empty:
        return pd.DataFrame(columns=["period_end", "revenue", "filed"])
    f["days"] = (f["end"] - f["start"]).dt.days
    first = f.sort_values("filed").drop_duplicates(["start", "end"], keep="first")
    q = first[first["days"].between(80, 100)]
    out = [(r.end, r.val, r.filed) for r in q.itertuples()]
    for y in first[first["days"].between(350, 380)].itertuples():
        inside = q[(q["start"] >= y.start) & (q["end"] <= y.end)]
        if len(inside) == 3 and not (q["end"] == y.end).any():
            out.append((y.end, y.val - inside["val"].sum(), y.filed))
    return pd.DataFrame(out, columns=["period_end", "revenue", "filed"]).sort_values("period_end").reset_index(drop=True)

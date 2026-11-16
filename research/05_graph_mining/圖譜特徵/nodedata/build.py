"""Build node value panels on Taiwan decision dates for every graph node that has a data source
(圖譜資料/ref/node_sources.csv).

    FINMIND_ENABLED=1 py -3.14 -m nodedata.build 2022-01-01 2024-12-31 --revenue-start 2020-01-01

Outputs in 圖譜資料/raw/nodedata/values/:
    residual_return.parquet   decision date x node, sum of residual returns of the sessions since the
                              previous decision (values.to_decision_dates)
    revenue_surprise.parquet  decision date x node, latest surprise available before the decision
    coverage.csv              per node: source used, share of decision dates with a value, proxy parent
The 150 are built from the same snapshots and providers as the data layer uses, so the trial run does not
wait on them; when the data layer delivers, its 150 can be compared column by column.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

import pandas as pd

from .foreign import FINMIND_FOREIGN, finmind_daily, sec_quarterly_revenue, yahoo_daily
from .joyce import FinMindProvider, HttpClient, ProviderError, TickerBook
from .tw import HtmlArchive, mops_revenue, tw_closes, tw_ex_rights, tw_monthly_revenue, tw_return_indices
from .values import adj_returns, market_residual, revenue_surprise, step_values, to_decision_dates, tw_returns

DATA = Path(__file__).resolve().parents[2] / "圖譜資料"
RAW = DATA / "raw" / "nodedata"
# local market index for the residual, by Yahoo symbol suffix ("" = US listing)
INDEX = {"": "^GSPC", ".T": "^N225", ".KS": "^KS11", ".KQ": "^KQ11", ".SS": "000001.SS", ".SZ": "399001.SZ",
         ".HK": "^HSI", ".SR": "^TASI.SR", ".DE": "^GDAXI", ".PA": "^FCHI", ".AS": "^AEX", ".L": "^FTSE",
         ".SW": "^SSMI", ".BR": "^BFX"}
MONTHLY_MAX_AGE, QUARTERLY_MAX_AGE = 62, 200
TW_PRICE = {"data_layer", "twse", "tpex"}


def suffix(symbol: str) -> str:
    return "." + symbol.rsplit(".", 1)[1] if "." in symbol and not symbol.startswith("^") else ""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("start")
    ap.add_argument("end")
    ap.add_argument("--revenue-start", default="2020-01-01")
    ap.add_argument("--window", type=int, default=120, help="residual beta window (candidates 60/120/250)")
    a = ap.parse_args()

    src = pd.read_csv(DATA / "ref" / "node_sources.csv", dtype=str, keep_default_na=False)
    tw_ids = src["price_source"].isin(TW_PRICE) | src["revenue_source"].isin({"data_layer", "finmind"})
    src.loc[tw_ids & (src["price_symbol"] == ""), "price_symbol"] = src["node_id"]
    src.loc[tw_ids & (src["revenue_id"] == ""), "revenue_id"] = src["node_id"]
    names = DATA / "ref" / "name_dict.csv"
    market_of = dict(pd.read_csv(names, dtype=str, keep_default_na=False)[["code", "market"]].values)
    http = HttpClient(RAW / "http", interval=2)
    log = []

    def index_returns(idx):
        return adj_returns(yahoo_daily(idx, a.start, a.end, http)[["adjclose"]])["adjclose"]

    # Taiwan prices -> residual returns on the TW calendar, which also gives the decision dates
    tw = src[src["price_source"].isin(TW_PRICE)]
    close = tw_closes(pd.bdate_range(a.start, a.end), tw["price_symbol"], http)
    decisions = close.index
    ret = tw_returns(close, tw_ex_rights(a.start, a.end, http))
    em = src.loc[src["price_source"] == "tpex_emerging", "price_symbol"]
    tpex = {t for t in ret.columns if market_of.get(t) == "TPEx"} | set(em)
    if len(em) and os.getenv("FINMIND_ENABLED") == "1":
        fp = FinMindProvider(http, TickerBook({t: "TPEx" for t in em}))
        rows = [(r["trade_date"], t, r["close"]) for t in em for r in fp.get_daily_prices(t, a.start, a.end)]
        if rows:
            ec = pd.DataFrame(rows, columns=["date", "ticker", "close"]).assign(date=lambda d: pd.to_datetime(d["date"]))
            ec = ec.pivot_table(index="date", columns="ticker", values="close").reindex(decisions)
            ret = ret.join(ec / ec.ffill().shift(1) - 1)
        log += [(t, "emerging board: no ex-rights table, unadjusted returns") for t in em]
    # official total-return indices: TWSE stocks on TAIEX TR, TPEx and emerging-board stocks on the TPEx TR
    idx = tw_return_indices(a.start, a.end, http).reindex(decisions)
    idx_ret = idx / idx.shift(1) - 1
    sessions = {}
    for mk, cols in (("TWSE", [c for c in ret.columns if c not in tpex]), ("TPEx", [c for c in ret.columns if c in tpex])):
        if cols:
            sessions[f"TW_{mk}"] = market_residual(ret[cols], idx_ret[mk], a.window)

    # foreign prices: symbols sharing an index share its market's calendar
    fy = src[src["price_source"] == "yahoo"]
    for idx, symbols in fy.groupby(fy["price_symbol"].map(lambda s: INDEX.get(suffix(s), "none")))["price_symbol"]:
        cols = {}
        for s in symbols:
            px = _foreign_prices(s, a.start, a.end, http, log)
            if px is not None:
                cols[s] = adj_returns(px[["adjclose"]])["adjclose"]
        if not cols:
            continue
        try:
            m = index_returns(idx) if idx != "none" else None
        except ProviderError as e:
            m = None
            log.append((idx, f"index unavailable ({e}); raw returns used"))
        panel = pd.DataFrame(cols).sort_index()
        if m is None or m.dropna().empty:
            log += [(s, f"no usable index {idx}; raw returns used") for s in cols]
            sessions[idx] = panel
        else:
            sessions[idx] = market_residual(panel, m, a.window)
    by_symbol = pd.concat([to_decision_dates(s, decisions) for s in sessions.values()], axis=1)

    # revenue surprises
    events = []
    listed = src[src["revenue_source"].isin(["data_layer", "finmind"])]
    if os.getenv("FINMIND_ENABLED") == "1" and len(listed):
        rev = tw_monthly_revenue({t: market_of.get(t, "TWSE") for t in listed["revenue_id"]}, a.revenue_start, a.end, http)
        events.append(_monthly_events(rev))
    else:
        log.append(("*", "FINMIND_ENABLED not set: listed Taiwan revenue skipped"))
    html = HtmlArchive(RAW / "html")
    for kind in ("rotc", "pub"):
        ids = set(src.loc[src["revenue_source"] == f"mops_{kind}", "revenue_id"])
        if ids:
            rev = mops_revenue(kind, a.revenue_start, a.end, html)
            rev = rev[rev["code"].isin(ids)].rename(columns={"code": "node"})[["node", "period", "revenue"]]
            events.append(_monthly_events(rev))
    ua = (DATA / "raw" / "sec_user_agent.txt").read_text(encoding="utf-8").strip()
    sec = HttpClient(RAW / "http", interval=0.25)
    for cik in sorted(set(src.loc[src["revenue_source"] == "sec_xbrl", "revenue_id"])):
        q = sec_quarterly_revenue(cik, sec, ua)
        if len(q):
            q = q.assign(node=cik, period=pd.PeriodIndex(q["period_end"], freq="Q"))
            s = revenue_surprise(q[["node", "period", "revenue"]], season=4, n_yoy=4, sd_window=12, min_hist=6)
            filed = q.drop_duplicates("period", keep="last").set_index("period")["filed"]
            events.append(pd.DataFrame({"node": cik, "available": s["period"].map(filed).values,
                                        "value": s["surprise"].values, "max_age": QUARTERLY_MAX_AGE}))
    ev = pd.concat(events, ignore_index=True) if events else pd.DataFrame(columns=["node", "available", "value", "max_age"])
    surprise_by_id = pd.concat([step_values(g, decisions, int(age)) for age, g in ev.groupby("max_age")], axis=1) \
        if len(ev) else pd.DataFrame(index=decisions)

    # map source ids back to node ids; proxy nodes take their parent's columns
    residual, surprise, cov = {}, {}, []
    for r in src.itertuples():
        own_r = by_symbol.get(r.price_symbol) if r.price_source != "none" and r.price_symbol else None
        own_s = surprise_by_id.get(r.revenue_id) if r.revenue_id else None
        if own_r is not None:
            residual[r.node_id] = own_r
        if own_s is not None:
            surprise[r.node_id] = own_s
    for r in src[src["proxy_parent"] != ""].itertuples():
        if r.node_id not in residual and r.proxy_parent in residual:
            residual[r.node_id] = residual[r.proxy_parent]
        if r.node_id not in surprise and r.proxy_parent in surprise:
            surprise[r.node_id] = surprise[r.proxy_parent]
    R = pd.DataFrame(residual, index=decisions)
    S = pd.DataFrame(surprise, index=decisions)
    for r in src.itertuples():
        cov.append(dict(node_id=r.node_id, category=r.category, price_source=r.price_source,
                        revenue_source=r.revenue_source, proxy_parent=r.proxy_parent,
                        residual_share=R[r.node_id].notna().mean() if r.node_id in R else 0.0,
                        surprise_share=S[r.node_id].notna().mean() if r.node_id in S else 0.0))
    out = RAW / "values"
    out.mkdir(parents=True, exist_ok=True)
    R.to_parquet(out / "residual_return.parquet")
    S.to_parquet(out / "revenue_surprise.parquet")
    pd.DataFrame(cov).to_csv(out / "coverage.csv", index=False, encoding="utf-8")
    pd.DataFrame(log, columns=["id", "problem"]).to_csv(out / "problems.csv", index=False, encoding="utf-8")
    print(f"decisions {len(decisions)}; residual {R.shape[1]} nodes; surprise {S.shape[1]} nodes; problems {len(log)}")


def _foreign_prices(symbol, start, end, http, log):
    """Yahoo first; FinMind (US, Japan) when Yahoo fails or starts more than 10 days late."""
    late = pd.Timestamp(start) + pd.Timedelta(days=10)
    px = None
    try:
        px = yahoo_daily(symbol, start, end, http)
    except ProviderError as e:
        log.append((symbol, f"yahoo: {e}"))
    if (px is None or px.empty or px.index[0] > late) and suffix(symbol) in FINMIND_FOREIGN \
            and os.getenv("FINMIND_ENABLED") == "1":
        try:
            fm = finmind_daily(symbol, start, end, http)
            if len(fm) and (px is None or px.empty or fm.index[0] < px.index[0]):
                log.append((symbol, "FinMind used: Yahoo history missing or late"))
                return fm
        except (ProviderError, KeyError) as e:
            log.append((symbol, f"finmind: {e}"))
    if px is not None and len(px) and px.index[0] > late:
        log.append((symbol, f"history starts {px.index[0].date()}"))
    return px if px is not None and len(px) else None


def _monthly_events(rev: pd.DataFrame) -> pd.DataFrame:
    """Taiwan monthly revenue: available on the 10th of the next month (legal deadline)."""
    s = revenue_surprise(rev)
    avail = (s["period"].dt.end_time.dt.normalize() + pd.Timedelta(days=10))
    return pd.DataFrame({"node": s["node"].values, "available": avail.values, "value": s["surprise"].values,
                         "max_age": MONTHLY_MAX_AGE})


if __name__ == "__main__":
    main()

"""Issued shares of every listed stock at each snapshot month-end -> raw/group/shares.csv (ym, code, shares,
name = 證券名稱 short name that day).

Denominator for ownership_pct. Same sources as 圖譜特徵/nodedata/tw.py::tw_shares (TWSE MI_QFIIS 發行股數,
TPEx dailyQuotes 發行股數). 2011-2024 month-ends are read from the node-data cache (raw/nodedata/http/,
read only, never written); later month-ends are fetched once into raw/group/http/.
MI_QFIIS share counts lag ex-rights dates by a few weeks (research/29), so pct is off by the size of a
recent stock dividend at most.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

from group_common import RAW, ROOT
from group_10_fetch import SNAPSHOTS

sys.path.insert(0, str(ROOT.parent / "圖譜特徵"))
from nodedata.joyce import HttpClient  # noqa: E402

NODE_HTTP = ROOT / "raw" / "nodedata" / "http"
TWSE = "https://www.twse.com.tw/fund/MI_QFIIS"
TPEX = "https://www.tpex.org.tw/www/zh-tw/afterTrading/dailyQuotes"


def requests_for(d: pd.Timestamp):
    return [(TWSE, dict(date=d.strftime("%Y%m%d"), selectType="ALLBUT0999", response="json")),
            (TPEX, dict(date=d.strftime("%Y/%m/%d"), response="json", id=""))]


def node_cache(url, params):
    key = hashlib.sha256(json.dumps([url, params], sort_keys=True).encode()).hexdigest()
    p = NODE_HTTP / f"{key}.latest.json"
    return json.loads(p.read_text(encoding="utf-8"))["payload"] if p.exists() else None


def parse(url, payload, ym):
    rows = []
    if url == TWSE:
        if payload.get("stat") == "OK" and payload.get("data"):
            f = payload["fields"]
            rows += [(ym, r[f.index("證券代號")].strip(), r[f.index("發行股數")], r[f.index("證券名稱")].strip())
                     for r in payload["data"]]
    else:
        for t in payload.get("tables") or []:
            f = t.get("fields", [])
            if "發行股數" in f and "代號" in f:
                rows += [(ym, r[f.index("代號")].strip(), r[f.index("發行股數")], r[f.index("名稱")].strip())
                         for r in t.get("data", [])]
    return rows


def main():
    days = pd.read_csv(ROOT / "raw" / "nodedata" / "market" / "trading_days.csv", parse_dates=["date"]).date
    month_end = days.groupby(days.dt.to_period("M")).max()
    http = HttpClient(RAW / "http", interval=3.2)
    rows = []
    for ym in SNAPSHOTS:
        per = pd.Period(ym)
        if per in month_end.index:
            for url, params in requests_for(month_end[per]):
                payload = node_cache(url, params)
                if payload is None:
                    raise SystemExit(f"node-data cache miss {ym} {url}")
                rows += parse(url, payload, ym)
        else:  # after the node-data calendar: walk back from the last weekday until both markets answer
            for d in pd.bdate_range(per.start_time, per.end_time)[::-1]:
                got = []
                for url, params in requests_for(d):
                    payload, _, _ = http.get(url, params)
                    got.append(parse(url, payload, ym))
                if all(got):
                    rows += got[0] + got[1]
                    print(ym, "from", d.date())
                    break
    df = pd.DataFrame(rows, columns=["ym", "code", "shares", "name"])
    df["shares"] = pd.to_numeric(df.shares.astype(str).str.replace(",", ""), errors="coerce")
    df = df.dropna().drop_duplicates(["ym", "code"], keep="first")
    df.to_csv(RAW / "shares.csv", index=False)
    print(df.groupby("ym").size().to_string())


if __name__ == "__main__":
    main()

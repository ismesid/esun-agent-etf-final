"""TWSE 公開資料：加權指數日資料（FMTQIK）與外資買賣超（BFI82U）。

taiex(start, end)            -> DataFrame(close, chg, value_bn)，index=日期
foreign_net(date)            -> 外資及陸資(不含外資自營商)買賣差額，億元；休市為 None
foreign_net_series(dates)    -> Series
CLI: python market_public.py --from 2026-04-01 --to 2026-11-08
"""
import argparse
import json
import os
import time
from datetime import date as _date, datetime, timedelta, timezone

import pandas as pd
import requests

TZ = timezone(timedelta(hours=8))
BASE = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(BASE, "cache", "twse")
HEADERS = {"User-Agent": "Mozilla/5.0 (research; esun ai_branch)"}
SLEEP = 2.0
_last_req = 0.0


def _get(url: str) -> dict:
    """GET 並回傳 JSON；請求間隔 SLEEP 秒，失敗重試 3 次。"""
    global _last_req
    err = None
    for attempt in range(3):
        wait = SLEEP - (time.time() - _last_req)
        if wait > 0:
            time.sleep(wait)
        _last_req = time.time()
        try:
            r = requests.get(url, headers=HEADERS, timeout=20)
            if r.status_code == 200:
                return r.json()
            err = f"HTTP {r.status_code}"
        except Exception as e:
            err = repr(e)
        time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"TWSE 請求失敗: {url} ({err})")


def _now():
    return datetime.now(TZ)


def _read(path):
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError):     # 中斷留下的壞檔 → 當作沒有快取, 重抓覆蓋
        return None


def _write(path, obj):
    os.makedirs(CACHE_DIR, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, path)


def _after(fetched_at: str, cutoff: datetime) -> bool:
    try:
        return datetime.fromisoformat(fetched_at) > cutoff
    except Exception:
        return False


# ---------- 加權指數 ----------

def _month_raw(ym: str) -> dict:
    """回傳 FMTQIK 原始 JSON（含快取）。ym='YYYYMM'。"""
    path = os.path.join(CACHE_DIR, f"FMTQIK_{ym}.json")
    c = _read(path)
    y, m = int(ym[:4]), int(ym[4:])
    nxt = datetime(y + (m == 12), m % 12 + 1, 1, 19, 0, tzinfo=TZ)
    if c and _after(c["fetched_at"], nxt):
        return c["resp"]
    resp = _get(f"https://www.twse.com.tw/exchangeReport/FMTQIK?response=json&date={ym}01")
    _write(path, {"fetched_at": _now().isoformat(timespec="seconds"), "resp": resp})
    return resp


def _num(s) -> float:
    return float(str(s).replace(",", ""))


def taiex(start: str, end: str) -> pd.DataFrame:
    """加權指數日資料。close=收盤指數、chg=漲跌點數、value_bn=成交金額(億元)。"""
    s, e = pd.Timestamp(start), pd.Timestamp(end)
    rows = []
    for p in pd.period_range(s, e, freq="M"):
        resp = _month_raw(p.strftime("%Y%m"))
        for r in resp.get("data") or []:
            y, mo, d = r[0].split("/")
            dt = pd.Timestamp(int(y) + 1911, int(mo), int(d))
            if s <= dt <= e:
                rows.append((dt, _num(r[4]), _num(r[5]), _num(r[2]) / 1e8))
    df = pd.DataFrame(rows, columns=["date", "close", "chg", "value_bn"])
    return df.drop_duplicates("date").set_index("date").sort_index()


# ---------- 外資買賣超 ----------

def _day_raw(d: str) -> dict:
    """回傳 BFI82U 原始 JSON（含快取）。d='YYYY-MM-DD'。非交易日回傳無資料的訊息並快取。"""
    ymd = d.replace("-", "")
    path = os.path.join(CACHE_DIR, f"BFI82U_{ymd}.json")
    c = _read(path)
    cutoff = datetime.strptime(d, "%Y-%m-%d").replace(hour=19, tzinfo=TZ)
    if c and (c["resp"].get("stat") == "OK" or _after(c["fetched_at"], cutoff)):
        return c["resp"]
    resp = _get(f"https://www.twse.com.tw/fund/BFI82U?response=json&dayDate={ymd}&type=day")
    _write(path, {"fetched_at": _now().isoformat(timespec="seconds"), "resp": resp})
    return resp


def foreign_net(date: str):
    """外資及陸資(不含外資自營商)買賣差額，億元；非交易日回傳 None。"""
    resp = _day_raw(date)
    if resp.get("stat") != "OK":
        return None
    for r in resp.get("data") or []:
        if r[0].startswith("外資及陸資"):              # 「外資及陸資(不含外資自營商)」；另一列「外資自營商」不以此開頭
            return _num(r[3]) / 1e8
    return None


def foreign_net_series(dates: list) -> pd.Series:
    vals = [foreign_net(d) for d in dates]
    return pd.Series(vals, index=pd.to_datetime(dates), name="foreign_net_bn", dtype="float64")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="a", required=True)
    ap.add_argument("--to", dest="b", required=True)
    ap.add_argument("--foreign-from", default="2026-07-01")
    args = ap.parse_args()
    df = taiex(args.a, args.b)
    print(f"TAIEX rows={len(df)}")
    print(df.head(2).to_string())
    print(df.tail(2).to_string())
    d = max(pd.Timestamp(args.a), pd.Timestamp(args.foreign_from)).date()
    end = min(pd.Timestamp(args.b).date(), _now().date())
    ds = []
    while d <= end:
        if d.weekday() < 5:
            ds.append(d.isoformat())
        d += timedelta(days=1)
    s = foreign_net_series(ds)
    ok = s.dropna()
    print(f"foreign_net weekdays={len(ds)} with_data={len(ok)}")
    print(ok.head(3).round(2).to_string())


if __name__ == "__main__":
    main()

"""鉅亨網台股新聞歷史快取（只用 stdlib + requests）。

fetch_day(date)       抓一天並快取到 cache/cnyes/<date>.json
normalize(item)       原始 API dict -> 乾淨 dict
items_between(a, b)   只讀快取，回傳 a < ts <= b 的新聞
CLI: python news.py --from 2026-07-27 --to 2026-11-08
"""
import argparse
import ast
import html
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone

import requests

TZ = timezone(timedelta(hours=8))
BASE = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(BASE, "cache", "cnyes")
API = "https://api.cnyes.com/media/api/v1/newslist/category/tw_stock"
HEADERS = {"User-Agent": "Mozilla/5.0 (research; esun ai_branch)"}
SLEEP = 2.0
_last_req = 0.0


def _get(params: dict) -> dict:
    """GET 一次，每次請求前確保與上一次相隔 SLEEP 秒；失敗重試 3 次。"""
    global _last_req
    err = None
    for attempt in range(3):
        wait = SLEEP - (time.time() - _last_req)
        if wait > 0:
            time.sleep(wait)
        _last_req = time.time()
        try:
            r = requests.get(API, params=params, headers=HEADERS, timeout=20)
            if r.status_code == 200:
                return r.json()
            err = f"HTTP {r.status_code}"
        except Exception as e:  # 網路錯誤、JSON 解析錯誤
            err = repr(e)
        time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"cnyes 請求失敗: {params} ({err})")


def _path(date: str) -> str:
    return os.path.join(CACHE_DIR, f"{date}.json")


def _day_bounds(date: str):
    d = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=TZ)
    return d, int(d.timestamp()), int((d + timedelta(days=1)).timestamp()) - 1


def _is_complete(data: dict, date: str) -> bool:
    d, _, _ = _day_bounds(date)
    cutoff = d + timedelta(days=1, hours=6)
    try:
        return datetime.fromisoformat(data["fetched_at"]) > cutoff
    except Exception:
        return False


def _load(date: str):
    p = _path(date)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def fetch_day(date: str, force: bool = False) -> list:
    """抓某天（台北時間）全部新聞，回傳原始 items。"""
    if not force:
        cached = _load(date)
        if cached and _is_complete(cached, date):
            return cached["items"]
    _, start, end = _day_bounds(date)
    items, seen, page, total = [], set(), 1, 0
    while True:
        j = _get({"startAt": start, "endAt": end, "limit": 30, "page": page})
        block = j.get("items") or {}
        total = block.get("total", total)
        for it in block.get("data") or []:
            nid = str(it.get("newsId"))
            if nid not in seen:
                seen.add(nid)
                items.append(it)
        if page >= (block.get("last_page") or 0) or not block.get("data"):
            break
        page += 1
    if len(items) != total:
        print(f"[warn] {date}: items={len(items)} != total={total}", file=sys.stderr)
    out = {"date": date, "fetched_at": datetime.now(TZ).isoformat(timespec="seconds"),
           "total": total, "items": items}
    os.makedirs(CACHE_DIR, exist_ok=True)
    tmp = _path(date) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    os.replace(tmp, _path(date))
    return items


def _strip(h) -> str:
    s = html.unescape(h or "")
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def _codes(market) -> list:
    if isinstance(market, str):
        try:
            market = ast.literal_eval(market)
        except Exception:
            return re.findall(r"'code':\s*'(\d{4,6})'", market)
    out = []
    for m in market or []:
        c = str(m.get("code", "")) if isinstance(m, dict) else ""
        if re.fullmatch(r"\d{4,6}", c) and c not in out:
            out.append(c)
    return out


def normalize(it: dict) -> dict:
    ts = int(it["publishAt"])
    return {
        "id": "N" + str(it["newsId"]),
        "published_at": datetime.fromtimestamp(ts, TZ).isoformat(timespec="seconds"),
        "ts": ts,
        "codes": _codes(it.get("market")),
        "title": _strip(it.get("title")),
        "summary": _strip(it.get("summary")),
        "text": _strip(it.get("content")),
    }


def items_between(start_ts: int, end_ts: int) -> list:
    """只讀快取：start_ts < ts <= end_ts，去重、依 ts 升冪。"""
    d = datetime.fromtimestamp(start_ts, TZ).date()
    last = datetime.fromtimestamp(end_ts, TZ).date()
    res = {}
    while d <= last:
        ds = d.isoformat()
        data = _load(ds)
        if data is None:
            raise FileNotFoundError(ds)
        for it in data["items"]:
            n = normalize(it)
            if start_ts < n["ts"] <= end_ts:
                res[n["id"]] = n
        d += timedelta(days=1)
    return sorted(res.values(), key=lambda x: (x["ts"], x["id"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="a", required=True)
    ap.add_argument("--to", dest="b", required=True)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    d = datetime.strptime(args.a, "%Y-%m-%d").date()
    end = datetime.strptime(args.b, "%Y-%m-%d").date()
    while d <= end:
        ds = d.isoformat()
        cached = _load(ds)
        if cached and _is_complete(cached, ds) and not args.force:
            print(f"{ds}  {len(cached['items']):4d}  (cached)", flush=True)
        else:
            items = fetch_day(ds, force=args.force)
            print(f"{ds}  {len(items):4d}", flush=True)
        d += timedelta(days=1)


if __name__ == "__main__":
    main()

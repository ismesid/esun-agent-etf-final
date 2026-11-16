"""AI CUP 2026 文字探勘：第 1 步，收集 FinMind 個股新聞。

安裝：python -m pip install requests pandas
執行：python collect_news.py --date 2026-10-08 --stocks 2330 2317 2454
區間：python collect_news.py --start 2026-09-01 --end 2026-10-14 --stocks-file universe/ai_candidates_104.csv
可選：環境變數 FINMIND_TOKEN，用於提高 API 額度。

注意：來源 date 欄位的時區與最初公開時間仍須驗證，不能直接用於嚴格歷史回測。
"""

import argparse
import hashlib
import html
import json
import time
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests
import urllib3

API_URL = "https://api.finmindtrade.com/api/v4/data"
TW_TZ = timezone(timedelta(hours=8))
COLUMNS = [
    "article_id", "stock_id", "published_at_source", "retrieved_at_taipei",
    "source", "title", "description", "url",
]


def clean_text(value):
    """初步清除簡單 HTML 格式，保留來源網址在 url 欄位。"""
    value = html.unescape(str(value or ""))
    value = re.sub(r"<[^>]*>", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def fetch_news(stock_id, date, session=None):
    session = session or requests.Session()
    token = os.environ.get("FINMIND_TOKEN", "").strip()
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    resp = session.get(
        API_URL,
        params={
            "dataset": "TaiwanStockNews",
            "data_id": stock_id,
            "start_date": date,
        },
        headers=headers,
        timeout=30,
    )
    resp.raise_for_status()
    payload = resp.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ValueError(f"FinMind 回傳格式不正確：{str(payload)[:300]}")
    if payload.get("status") not in (None, 200, "200"):
        raise ValueError(f"FinMind API 狀態異常：{payload.get('msg', payload.get('status'))}")

    now = datetime.now(TW_TZ).isoformat(timespec="seconds")
    records = []
    for item in payload["data"]:
        title = clean_text(item.get("title"))
        description = clean_text(item.get("description"))
        if not title and not description:
            continue
        published_at_source = str(item.get("date") or "").strip()
        url = str(item.get("link") or "").strip()
        source = str(item.get("source") or "").strip()
        sid = str(item.get("stock_id") or stock_id).strip()
        key = f"{sid}|{published_at_source}|{url}|{title}"
        records.append({
            "article_id": hashlib.sha256(key.encode("utf-8")).hexdigest()[:16],
            "stock_id": sid,
            "published_at_source": published_at_source,
            "retrieved_at_taipei": now,
            "source": source,
            "title": title,
            "description": description,
            "url": url,
        })
    return records


def daterange(start, end):
    d = datetime.strptime(start, "%Y-%m-%d")
    e = datetime.strptime(end, "%Y-%m-%d")
    while d <= e:
        yield d.strftime("%Y-%m-%d")
        d += timedelta(days=1)


NETWORK_ERRORS = (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError,
                  urllib3.exceptions.HTTPError, ConnectionError, TimeoutError, json.JSONDecodeError)


def classify_error(exc):
    """'network'（等一下重試同一組）、'quota'（額度用完）、'data'（明確的資料錯誤，跳過）。
    依例外型別與 HTTP 狀態碼判斷，不看訊息字串（網路錯誤的訊息含完整網址，字串比對會誤判）。"""
    if isinstance(exc, requests.HTTPError):
        code = getattr(exc.response, "status_code", None)
        if code in (402, 429):
            return "quota"
        if code is None or code >= 500:
            return "network"                  # 伺服器暫時故障
        return "data"                         # 400、404 等
    if isinstance(exc, NETWORK_ERRORS):       # 斷線、DNS 失敗、逾時、回應被截斷／被導到登入頁
        return "network"
    if isinstance(exc, ValueError) and "limit" in str(exc).lower():   # FinMind 回傳 status≠200 且訊息是額度上限
        return "quota"
    if isinstance(exc, (requests.RequestException, ValueError)):
        return "data"                         # FinMind 回傳格式／狀態錯誤
    return "bug"                              # 程式錯誤：停下來，不要把所有組都標成失敗


def fetch_with_retry(sid, date, session, wait=60, long_wait=300, long_after=10, sleep=None, on_first_fail=None,
                     fetch=None):
    """網路錯誤不跳過：等 wait 秒重試同一組；連續失敗 long_after 次後改等 long_wait 秒。其他錯誤照樣丟出。
    fetch：實際抓資料的函式 fetch(sid, date, session=...)，預設 fetch_news（fetch_month_revenue.py 也共用這段）。"""
    fails = 0
    while True:
        try:
            return (fetch or fetch_news)(sid, date, session=session)
        except Exception as exc:
            if classify_error(exc) != "network":
                raise
            fails += 1
            if fails == 1 and on_first_fail:
                on_first_fail()               # 斷線前先存檔
            w = long_wait if fails >= long_after else wait
            print(f"{datetime.now():%Y-%m-%d %H:%M:%S} 網路中斷，等待中（{sid} {date} 連續失敗 {fails} 次，"
                  f"{w} 秒後重試）：{type(exc).__name__}", flush=True)
            (sleep or time.sleep)(w)


def main():
    parser = argparse.ArgumentParser(description="蒐集 FinMind 個股新聞（可日期區間、可續抓、可整晚無人看管）")
    parser.add_argument("--date", help="單一天 YYYY-MM-DD（相容舊用法）")
    parser.add_argument("--start", help="起日 YYYY-MM-DD")
    parser.add_argument("--end", help="迄日 YYYY-MM-DD（含）")
    parser.add_argument("--stocks", nargs="+", default=["2330", "2317", "2454"])
    parser.add_argument("--stocks-file", help="股票名單 CSV（stock_id 或 code 欄位），優先於 --stocks")
    parser.add_argument("--days-of-month", default="",
                        help="只抓每月這些日，例如 1-11（月營收公告集中在每月 10 日前，e_rule 只需要這段）")
    parser.add_argument("--oldest-first", action="store_true", help="預設從最新日期往回抓，中斷時手上是最近的資料")
    parser.add_argument("--output", default="data/raw/news.csv")
    parser.add_argument("--sleep", type=float, default=0.5, help="每次請求間隔秒數")
    parser.add_argument("--quota-wait", type=int, default=1200,
                        help="額度用完時等待秒數後自動重試；設 0 則直接存檔停止")
    parser.add_argument("--net-wait", type=int, default=60, help="網路中斷時等待秒數（重試同一組，不跳過）")
    parser.add_argument("--net-long-wait", type=int, default=300, help="連續失敗 10 次後改等這麼久")
    args = parser.parse_args()
    start = args.start or args.date or "2026-10-08"
    end = args.end or args.date or start
    for d in (start, end):
        try:
            datetime.strptime(d, "%Y-%m-%d")
        except ValueError:
            parser.error("日期請使用 YYYY-MM-DD 格式")
    stocks = args.stocks
    if args.stocks_file:
        from universe import load_stock_list
        stocks = load_stock_list(args.stocks_file)
    days = list(daterange(start, end))
    if args.days_of_month:
        lo, _, hi = args.days_of_month.partition("-")
        lo, hi = int(lo), int(hi or lo)
        days = [d for d in days if lo <= int(d[8:10]) <= hi]
    if not args.oldest_first:
        days = days[::-1]

    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    done_path = target.with_suffix(".done.csv")       # 紀錄已抓過的 (股票, 日期)，中斷後可續抓
    done = set()
    if done_path.exists():
        dd = pd.read_csv(done_path, dtype=str)
        done = set(zip(dd["stock_id"], dd["date"]))
    old = pd.read_csv(target, dtype={"stock_id": str}, encoding="utf-8-sig") if target.exists() else pd.DataFrame(columns=COLUMNS)

    jobs = [(sid, d) for d in days for sid in map(str, stocks) if (sid, d) not in done]
    print(f"待抓 {len(jobs)} 組（股票×日，{len(days)} 天 × {len(stocks)} 檔，已完成 {len(done)} 組會跳過）")
    rows, finished, failures = [], [], 0

    def flush():
        nonlocal old, rows, finished
        if rows:
            old = pd.concat([old, pd.DataFrame(rows, columns=COLUMNS)]).drop_duplicates(
                subset=["stock_id", "published_at_source", "url", "title"])
            old.to_csv(target, index=False, encoding="utf-8-sig")
        if finished:
            pd.DataFrame(finished).to_csv(done_path, mode="a", header=not done_path.exists(), index=False)
        rows, finished = [], []

    t0 = time.time()
    try:
      with requests.Session() as session:
        n = 0
        while n < len(jobs):
            sid, d = jobs[n]
            try:
                found = fetch_with_retry(sid, d, session, wait=args.net_wait, long_wait=args.net_long_wait,
                                         on_first_fail=flush)
            except Exception as exc:
                if classify_error(exc) == "quota":
                    flush()
                    if args.quota_wait <= 0:
                        print("額度用完，已存檔停止；重跑同一指令會從斷點繼續。", file=sys.stderr)
                        break
                    print(f"{datetime.now():%H:%M} 額度用完，已存檔，等待 {args.quota_wait // 60} 分鐘後重試…", flush=True)
                    time.sleep(args.quota_wait)
                    continue                      # 重試同一組，不跳過
                if classify_error(exc) == "bug":
                    flush()
                    raise
                failures += 1
                print(f"[{n + 1}/{len(jobs)}] {sid} {d}: 資料錯誤，跳過（之後重跑會再試）：{exc}", file=sys.stderr)
                n += 1
                continue
            rows.extend(found)
            finished.append({"stock_id": sid, "date": d})
            n += 1
            if n % 25 == 0 or found:
                rate = n / max(1.0, time.time() - t0) * 3600
                print(f"[{n}/{len(jobs)}] {sid} {d}: {len(found)} 筆（約 {rate:.0f} 次/小時）", flush=True)
            if n % 50 == 0:
                flush()                           # 定期存檔，斷電也只損失最多 50 組
            time.sleep(args.sleep)
    except KeyboardInterrupt:
        print("\n手動中斷，存檔中…（重跑同一指令會從斷點繼續）")
    flush()
    if jobs and failures == len(jobs):
        raise SystemExit("所有 API 請求皆失敗；請檢查連線或 FINMIND_TOKEN。")
    print(f"總計 {len(old)} 筆，已儲存：{target.resolve()}；失敗 {failures} 組（重跑會補抓）")


if __name__ == "__main__":
    main()

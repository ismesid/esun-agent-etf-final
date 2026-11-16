#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抓 FinMind 日價量（事件研究要用成交均價 = 成交金額 / 成交股數）。

若爬蟲組已經有價格檔，只要欄位含 date, stock_id 與 Trading_money+Trading_Volume（或 vwap / close）就能直接用。
執行：python fetch_prices.py --start 2024-06-01 --end 2026-10-14 --stocks-file universe/ai_candidates_104.csv
更新：python fetch_prices.py --start 2024-06-01 --end 2026-10-23 --stocks-file universe/ai_candidates_104.csv --update
  （已有的股票只補「該股最後一天之後 ~ --end」；沒有的股票從 --start 抓）
每檔一次請求（104 檔 = 104 次）。只有 HTTP 402/429（或回傳 status 402/429）算額度用完：存檔、等待後自動繼續；
其他錯誤記錄後跳過該檔，重跑會補抓。不加 --update 時已抓過的股票直接跳過。
"""
import argparse
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests

API_URL = "https://api.finmindtrade.com/api/v4/data"
QUOTA_CODES = {402, 429}


class QuotaError(Exception):
    pass


def fetch_one(session, sid, start, end, headers):
    r = session.get(API_URL, params={"dataset": "TaiwanStockPrice", "data_id": sid,
                                     "start_date": start, "end_date": end}, headers=headers, timeout=60)
    if r.status_code in QUOTA_CODES:
        raise QuotaError(f"HTTP {r.status_code}")
    r.raise_for_status()
    payload = r.json()
    status = payload.get("status")
    if status is not None and str(status) != "200":
        if str(status) in {str(c) for c in QUOTA_CODES}:
            raise QuotaError(f"status {status}: {payload.get('msg', '')}")
        raise RuntimeError(f"FinMind status {status}: {payload.get('msg', '')}")
    return pd.DataFrame(payload.get("data", []))


def plan_jobs(old, stocks, start, end, update):
    """回傳 [(stock_id, 起日)]。update 時已有的股票從該股最後日期的隔天開始；已到 end 的不抓。"""
    last = old.groupby("stock_id")["date"].max() if len(old) else pd.Series(dtype=str)
    jobs = []
    for sid in stocks:
        if sid not in last.index:
            jobs.append((sid, start))
        elif update:
            nxt = (pd.Timestamp(last[sid]) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
            if nxt <= end:
                jobs.append((sid, nxt))
    return jobs


def merge(frames):
    df = pd.concat(frames, ignore_index=True)
    df["date"] = df["date"].astype(str)
    return df.drop_duplicates(["stock_id", "date"], keep="last").sort_values(["stock_id", "date"], ignore_index=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--stocks", nargs="+", default=["2330", "2317", "2454"])
    ap.add_argument("--stocks-file")
    ap.add_argument("--update", action="store_true", help="已有的股票只補新日期（預設：已有的股票整檔跳過）")
    ap.add_argument("--output", default="data/raw/prices.csv")
    ap.add_argument("--quota-wait", type=int, default=600, help="額度用完時等待秒數；0 = 存檔後直接停止（daily_run 用）")
    args = ap.parse_args()
    stocks = args.stocks
    if args.stocks_file:
        from universe import load_stock_list
        stocks = load_stock_list(args.stocks_file)
    token = os.environ.get("FINMIND_TOKEN", "").strip()
    headers = {"Authorization": f"Bearer {token}"} if token else {}

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    old = pd.read_csv(out, dtype={"stock_id": str, "date": str}) if out.exists() else pd.DataFrame()
    todo = plan_jobs(old, stocks, args.start, args.end, args.update)
    n_new = sum(1 for sid, st in todo if st == args.start)
    print(f"需抓 {len(todo)} 檔（新股票 {n_new}、補新日期 {len(todo) - n_new}；已有 {old['stock_id'].nunique() if len(old) else 0} 檔）")

    frames = [old] if len(old) else []
    failed = []

    def save():
        df = merge(frames)
        df.to_csv(out, index=False, encoding="utf-8-sig")
        return df

    with requests.Session() as s:
      i = 0
      try:
        while i < len(todo):
            sid, st = todo[i]
            try:
                data = fetch_one(s, sid, st, args.end, headers)
            except QuotaError as e:
                if frames:
                    save()
                if args.quota_wait <= 0:
                    print(f"額度用完（{e}），已存檔停止；重跑會從斷點繼續。", file=sys.stderr)
                    failed.extend(sid for sid, _ in todo[i:])
                    break
                print(f"{datetime.now():%H:%M} 額度用完（{e}），已存檔，等待 {args.quota_wait // 60} 分鐘後重試…", flush=True)
                time.sleep(args.quota_wait)
                continue                      # 重試同一檔
            except Exception as e:            # 連線、HTTP 4xx/5xx、格式錯誤：記錄後跳過
                print(f"{sid}: 失敗，略過（重跑會補抓）：{e}", file=sys.stderr)
                failed.append(sid)
                i += 1
                continue
            if len(data):
                data = data[data["Trading_Volume"] > 0].copy()
                data["vwap"] = data["Trading_money"] / data["Trading_Volume"]
                frames.append(data)
            print(f"[{i + 1}/{len(todo)}] {sid} {st}~: {len(data)} 天", flush=True)
            i += 1
            if i % 20 == 0:
                save()
            time.sleep(0.3)
      except KeyboardInterrupt:
        print("\n手動中斷，存檔中…（重跑同一指令會從斷點繼續）")
    df = save() if frames else pd.DataFrame()
    print("已儲存：", out, len(df), "列，", df["stock_id"].nunique() if len(df) else 0, "檔",
          f"；最新日期 {df['date'].max()}" if len(df) else "")
    if failed:
        print(f"失敗 {len(failed)} 檔（重跑同一指令會補抓）：{' '.join(failed)}", file=sys.stderr)


if __name__ == "__main__":
    main()

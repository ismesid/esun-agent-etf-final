#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""月營收（FinMind TaiwanStockMonthRevenue）→ revenue 事件，與新聞事件合併。

為什麼：新聞的 e_rule 要靠標題剛好寫出 YoY，很多股票的月營收沒有新聞或標題沒數字。
官方月營收每檔每月都有，YoY 是精確值。

1. 抓：每檔一次請求（104 檔 = 104 次），--start 預設 2022-01-01（2023-01 的 YoY 需要 2022-01）。
   存到 data/raw/month_revenue.csv；重跑會跳過已抓的股票（--update 則從各股最後一筆重抓補新月份）。
   網路錯誤：等 60 秒重試同一檔，連續 10 次改等 5 分鐘；402/429 額度用完：存檔後等待（--quota-wait 0 則停止）；
   400/404 才跳過（與 collect_news.py 共用同一套判斷）。
2. 事件：YoY = 本月營收 / 去年同月 − 1；e_rule = tanh(YoY% / YOY_SCALE)；event_id = 股票_revenue_YYYY-MM（與新聞事件一致）。
   e_surprise = tanh((YoY_t − mean(YoY_{t−1}, YoY_{t−2}, YoY_{t−3})) / YOY_SCALE)：只用 t 以前的月份，三個月任一缺就 NaN
   （2022-01 起抓 → YoY 從 2023-01 起有 → e_surprise 從 2023-04 起有）。
   事件日（可交易日）＝ 下列兩者較早的那個：
     (a) create_time（FinMind 2026-04-21 起才有）日期的「下一個」交易日（保守，不管幾點公布）
     (b) 法定期限「之後」的第一個交易日。法定期限 = 次月 10 日；10 日遇假日順延到下一個上班日（證交法 36 條，
         以交易日曆近似上班日）。例：2026-10-10 週六 → 期限 10/12（一）→ 可交易日 10/13。期限過後一定已公布，不會前視。
   交易日曆（價格檔）開始之前的期限無法判斷 → 事件丟掉並計數（舊版會全部擠到價格檔第一天）。
   create_time 晚於期限的（例如 2026-04-21 FinMind 初始化時一次寫入的舊月份）因此改用 (b)，
   time_precision 標成 deadline_rule_ct_late；沒有 create_time 的標 deadline_rule；用 (a) 的標 create_time。
3. 合併（--merge-with event_scores.csv）：加 event_source（month_revenue / news）。
   同一 event_id 兩者都有 → 取可交易日較早的那筆（同一天則取 month_revenue，數字是官方的）。
   另外維持「同股票同類型同一可交易日只有一個事件」：沒期間的新聞事件（id 用日期）跟月營收同一天時只留月營收，避免重複計數。

執行
  python fetch_month_revenue.py --stocks-file universe/ai_candidates_104.csv \
      --merge-with data/processed/event_scores.csv --merged-out data/processed/event_scores_merged.csv
  python fetch_month_revenue.py --no-fetch ...   # 不呼叫 API，只用已抓的 month_revenue.csv 重算事件
之後事件研究：python event_study.py --events data/processed/event_scores_merged.csv --score-col e_rule ...
"""
import argparse
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import requests

import text_config as C
import text_time as TT
from collect_news import API_URL, classify_error, fetch_with_retry

KEY = ["stock_id", "revenue_year", "revenue_month"]
EVENT_COLS = ["event_id", "stock_id", "event_type", "tradable_date", "period_label", "event_status", "e_llm", "e_rule",
              "e_surprise", "yoy_pct", "yoy_prev3_mean", "period_labels_seen", "n_articles_event_day", "n_followups", "numeric_conflict",
              "review_required", "headline", "article_ids", "time_precision", "legal_deadline", "event_source"]


def fetch_revenue(stock_id, start, session=None, end=None):
    """一檔股票從 start 起的全部月營收。錯誤型別與 collect_news.fetch_news 相同，才能共用 classify_error。"""
    session = session or requests.Session()
    token = os.environ.get("FINMIND_TOKEN", "").strip()
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    params = {"dataset": "TaiwanStockMonthRevenue", "data_id": stock_id, "start_date": start}
    if end:
        params["end_date"] = end
    resp = session.get(API_URL, params=params, headers=headers, timeout=60)
    resp.raise_for_status()
    payload = resp.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ValueError(f"FinMind 回傳格式不正確：{str(payload)[:300]}")
    if payload.get("status") not in (None, 200, "200"):
        raise ValueError(f"FinMind API 狀態異常：{payload.get('msg', payload.get('status'))}")
    df = pd.DataFrame(payload["data"])
    if len(df):
        df["stock_id"] = df.get("stock_id", stock_id)
        df["stock_id"] = df["stock_id"].astype(str)
    return df


def normalize(raw):
    """補齊 revenue_year / revenue_month（舊資料只有 date = 次月 1 日）、create_time。"""
    df = raw.copy()
    df["stock_id"] = df["stock_id"].astype(str)
    d = pd.to_datetime(df["date"], errors="coerce")
    prev = d - pd.DateOffset(months=1)
    for col, alt in (("revenue_year", prev.dt.year), ("revenue_month", prev.dt.month)):
        v = pd.to_numeric(df[col], errors="coerce") if col in df else pd.Series(np.nan, index=df.index)
        df[col] = v.fillna(alt)
    df = df[df["revenue_year"].notna() & df["revenue_month"].notna()].copy()
    df["revenue_year"] = df["revenue_year"].astype(int)
    df["revenue_month"] = df["revenue_month"].astype(int)
    df["revenue"] = pd.to_numeric(df["revenue"], errors="coerce")
    if "create_time" not in df:
        df["create_time"] = ""
    df["create_time"] = df["create_time"].fillna("").astype(str).str.strip()
    return df.drop_duplicates(KEY, keep="last").sort_values(KEY, ignore_index=True)


def build_events(raw, cal, names=None, from_period="2023-01"):
    names = names or {}
    df = normalize(raw)
    prev = df[KEY + ["revenue"]].assign(revenue_year=df["revenue_year"] + 1).rename(columns={"revenue": "rev_ly"})
    df = df.merge(prev, on=KEY, how="left")
    df["period_label"] = df["revenue_year"].astype(str) + "-" + df["revenue_month"].map("{:02d}".format)
    ok = (df["rev_ly"] > 0) & df["revenue"].notna()
    df["yoy_pct"] = np.where(ok, (df["revenue"] / df["rev_ly"].where(ok) - 1) * 100, np.nan)
    # 驚奇：YoY_t − 前 3 個月 YoY 的平均（只用 t 以前的月份；t−1、t−2、t−3 任一缺就 NaN）
    df["_m"] = df["revenue_year"] * 12 + df["revenue_month"] - 1
    yoy_at = dict(zip(zip(df["stock_id"], df["_m"]), df["yoy_pct"]))
    lags = np.array([[yoy_at.get((s, m - k), np.nan) for k in (1, 2, 3)] for s, m in zip(df["stock_id"], df["_m"])]
                    ).reshape(len(df), 3)
    df["yoy_prev3_mean"] = np.where(np.isfinite(lags).all(axis=1), lags.mean(axis=1), np.nan)
    df["surprise_pct"] = df["yoy_pct"] - df["yoy_prev3_mean"]
    df = df[df["period_label"] >= from_period].copy()
    ok = df["yoy_pct"].notna()
    skipped = int((~ok).sum())
    df = df[ok].copy()

    tenth = pd.to_datetime(df["period_label"] + "-01") + pd.DateOffset(months=1) + pd.Timedelta(days=9)   # 次月 10 日
    before_cal = tenth < cal[0]
    n_before = int(before_cal.sum())
    df, tenth = df[~before_cal].copy(), tenth[~before_cal]
    lp = cal.searchsorted(pd.DatetimeIndex(tenth))                       # 10 日遇假日 → 順延到下一個交易日
    deadline = pd.Series([cal[p] if p < len(cal) else pd.NaT for p in lp], index=df.index)
    ct = pd.to_datetime(df["create_time"].str[:10], errors="coerce")
    has_ct = ct.notna()
    by_deadline = deadline + pd.Timedelta(days=1)                       # 法定期限「之後」的第一個交易日
    by_ct = ct + pd.Timedelta(days=1)
    use_ct = has_ct & (by_ct <= by_deadline)
    first = by_ct.where(use_ct, by_deadline)
    pos = cal.searchsorted(pd.DatetimeIndex(first.fillna(cal[-1] + pd.Timedelta(days=1))))
    df["tradable_date"] = [cal[p].strftime("%Y-%m-%d") if p < len(cal) and pd.notna(f) else "" for p, f in zip(pos, first)]
    df["time_precision"] = np.where(use_ct, "create_time", np.where(has_ct, "deadline_rule_ct_late", "deadline_rule"))
    df["legal_deadline"] = deadline.dt.strftime("%Y-%m-%d")
    df = df[df["tradable_date"] != ""]

    ev = pd.DataFrame({
        "event_id": df["stock_id"] + "_revenue_" + df["period_label"],
        "stock_id": df["stock_id"], "event_type": "revenue", "tradable_date": df["tradable_date"],
        "period_label": df["period_label"], "event_status": "actual", "e_llm": np.nan,
        "e_rule": np.tanh(df["yoy_pct"] / C.YOY_SCALE).round(4),
        "e_surprise": np.tanh(df["surprise_pct"] / C.YOY_SCALE).round(4),
        "yoy_pct": df["yoy_pct"].round(2), "yoy_prev3_mean": df["yoy_prev3_mean"].round(2),
        "period_labels_seen": df["period_label"], "n_articles_event_day": 0, "n_followups": 0,
        "numeric_conflict": False, "review_required": False,
        "headline": [f"{names.get(s, s)} {int(m)}月營收 {r / 1e8:,.2f} 億元，年增 {y:+.1f}%（月營收公告）"
                     for s, m, r, y in zip(df["stock_id"], df["revenue_month"], df["revenue"], df["yoy_pct"])],
        "article_ids": "", "time_precision": df["time_precision"], "legal_deadline": df["legal_deadline"],
        "event_source": "month_revenue",
    })[EVENT_COLS]
    ev = ev.sort_values(["tradable_date", "stock_id"], ignore_index=True)
    ev.attrs["n_before_calendar"] = n_before
    return ev, skipped


def merge_events(news, mr):
    """同一 event_id 取可交易日較早者（同日取 month_revenue）；同股票同類型同一可交易日只留一個（月營收優先）。"""
    news = news.copy()
    if "event_source" not in news:
        news["event_source"] = "news"
    news["event_source"] = news["event_source"].fillna("news")
    allev = pd.concat([mr, news], ignore_index=True)
    allev["_prio"] = (allev["event_source"] != "month_revenue").astype(int)
    allev = allev.sort_values(["tradable_date", "_prio"], kind="stable")
    allev = allev.drop_duplicates("event_id", keep="first")
    allev = allev.drop_duplicates(["stock_id", "event_type", "tradable_date"], keep="first")
    # 新聞較早而留下新聞列時，e_surprise 沿用同一 event_id 的月營收值（前 3 個月早已公布；YoY_t 就是新聞報導的那個數字）
    sur = mr.set_index("event_id")["e_surprise"] if "e_surprise" in mr else pd.Series(dtype=float)
    if "e_surprise" not in allev:
        allev["e_surprise"] = np.nan
    allev["e_surprise"] = allev["e_surprise"].fillna(allev["event_id"].map(sur))
    cols = [c for c in EVENT_COLS if c in allev] + [c for c in allev if c not in EVENT_COLS and c != "_prio"]
    return allev[cols].sort_values(["tradable_date", "stock_id"], ignore_index=True)


def fetch_all(args, stocks, out):
    old = pd.read_csv(out, dtype={"stock_id": str}, encoding="utf-8-sig") if out.exists() else pd.DataFrame()
    last = old.groupby("stock_id")["date"].max() if len(old) else pd.Series(dtype=str)
    jobs = [(s, args.start) for s in stocks if s not in last.index]
    if args.update:
        jobs += [(s, str(last[s])[:10]) for s in stocks if s in last.index]
    print(f"需抓 {len(jobs)} 檔（= {len(jobs)} 次請求；已有 {len(last)} 檔{'，--update 會重抓各股最後一筆起' if args.update else ''}）")
    frames, failed = ([old] if len(old) else []), []

    def save():
        if frames:
            df = pd.concat(frames, ignore_index=True)
            df["stock_id"] = df["stock_id"].astype(str)
            df = df.drop_duplicates(["stock_id", "date"], keep="last").sort_values(["stock_id", "date"])
            df.to_csv(out, index=False, encoding="utf-8-sig")

    sleep = lambda s: time.sleep(s)
    with requests.Session() as session:
        i = 0
        try:
            while i < len(jobs):
                sid, st = jobs[i]
                try:
                    data = fetch_with_retry(sid, st, session, wait=args.net_wait, long_wait=args.net_long_wait,
                                            on_first_fail=save, fetch=lambda s, d, session: fetch_revenue(s, d, session),
                                            sleep=sleep)
                except Exception as exc:
                    kind = classify_error(exc)
                    if kind == "quota":
                        save()
                        if args.quota_wait <= 0:
                            print("額度用完，已存檔停止；重跑同一指令會從斷點繼續。", file=sys.stderr)
                            failed += [s for s, _ in jobs[i:]]
                            break
                        print(f"{datetime.now():%H:%M} 額度用完，已存檔，等待 {args.quota_wait // 60} 分鐘後重試…", flush=True)
                        sleep(args.quota_wait)
                        continue
                    if kind == "bug":
                        save()
                        raise
                    print(f"[{i + 1}/{len(jobs)}] {sid}: 資料錯誤，跳過（重跑會再試）：{exc}", file=sys.stderr)
                    failed.append(sid)
                    i += 1
                    continue
                if len(data):
                    frames.append(data)
                print(f"[{i + 1}/{len(jobs)}] {sid}: {len(data)} 個月", flush=True)
                i += 1
                if i % 20 == 0:
                    save()
                sleep(args.sleep)
        except KeyboardInterrupt:
            print("\n手動中斷，存檔中…（重跑同一指令會從斷點繼續）")
    save()
    if failed:
        print(f"未完成 {len(failed)} 檔（重跑會補抓）：{' '.join(failed)}", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description="月營收 → revenue 事件（與新聞事件合併）")
    ap.add_argument("--stocks", nargs="+", default=["2330", "2317", "2454"])
    ap.add_argument("--stocks-file")
    ap.add_argument("--start", default="2022-01-01", help="抓取起日（要比 --from-period 早一年才算得出 YoY）")
    ap.add_argument("--from-period", default="2023-01", help="輸出事件的第一個營收月份")
    ap.add_argument("--no-fetch", action="store_true", help="不呼叫 API，只用已抓的資料重算事件")
    ap.add_argument("--update", action="store_true", help="已有的股票也重抓（從各股最後一筆起），補新月份")
    ap.add_argument("--raw", default="data/raw/month_revenue.csv")
    ap.add_argument("--prices", default="data/raw/prices.csv")
    ap.add_argument("--extend-to", default="2026-12-31")
    ap.add_argument("--events-out", default="data/processed/month_revenue_events.csv")
    ap.add_argument("--merge-with", help="新聞事件 event_scores.csv；給了就輸出合併檔")
    ap.add_argument("--merged-out", default="data/processed/event_scores_merged.csv")
    ap.add_argument("--sleep", type=float, default=0.5)
    ap.add_argument("--quota-wait", type=int, default=1200, help="額度用完時等待秒數；0 = 存檔後停止")
    ap.add_argument("--net-wait", type=int, default=60)
    ap.add_argument("--net-long-wait", type=int, default=300)
    args = ap.parse_args()

    stocks = args.stocks
    names = {}
    if args.stocks_file:
        from universe import load_stock_list
        stocks = load_stock_list(args.stocks_file)
        u = pd.read_csv(args.stocks_file, dtype=str, encoding="utf-8-sig")
        if "name" in u:
            names = dict(zip(u["code" if "code" in u else "stock_id"], u["name"]))
    out = Path(args.raw)
    out.parent.mkdir(parents=True, exist_ok=True)
    if args.no_fetch:
        print("--no-fetch：不呼叫 API")
    else:
        fetch_all(args, stocks, out)
    if not out.exists():
        raise SystemExit(f"沒有月營收資料 {out}")

    raw = pd.read_csv(out, dtype={"stock_id": str}, encoding="utf-8-sig", keep_default_na=False)
    raw = raw[raw["stock_id"].isin(stocks)]
    price_dates = pd.read_csv(args.prices, usecols=["date"])["date"] if Path(args.prices).exists() else None
    cal = TT.build_calendar(price_dates, extend_to=args.extend_to)
    ev, skipped = build_events(raw, cal, names, args.from_period)
    if ev.attrs.get("n_before_calendar"):
        print(f"⚠ 公告期限早於交易日曆開始（{cal[0]:%Y-%m-%d}）的 {ev.attrs['n_before_calendar']} 個事件已丟掉；要保留請把股價抓得更早")
    print(f"e_surprise 有值 {int(ev['e_surprise'].notna().sum())} / {len(ev)}（前 3 個月 YoY 不足者為 NaN）")
    Path(args.events_out).parent.mkdir(parents=True, exist_ok=True)
    ev.to_csv(args.events_out, index=False, encoding="utf-8-sig")
    print(f"月營收事件 {len(ev)}（{ev['stock_id'].nunique()} 檔，{ev['period_label'].min()} ~ {ev['period_label'].max()}）"
          f"；缺去年同月或營收 ≤ 0 跳過 {skipped}；已儲存 {args.events_out}")
    print("事件日依據：", ev["time_precision"].value_counts().to_dict())

    if args.merge_with:
        news = pd.read_csv(args.merge_with, dtype={"stock_id": str}, encoding="utf-8-sig")
        merged = merge_events(news, ev)
        merged.to_csv(args.merged_out, index=False, encoding="utf-8-sig")
        rev = merged[merged["event_type"] == "revenue"]
        print(f"合併：新聞事件 {len(news)} + 月營收 {len(ev)} → {len(merged)}；revenue 來源 {rev['event_source'].value_counts().to_dict()}"
              f"；已儲存 {args.merged_out}")


if __name__ == "__main__":
    main()

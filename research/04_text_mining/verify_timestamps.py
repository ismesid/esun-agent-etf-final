#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抽樣驗證 FinMind 新聞時間的時區與準確度（把 time_verification 從 not_verified 變成有證據）。

做法：抽 N 篇，打開原文網址，讀網頁自己標的發布時間
（meta article:published_time / JSON-LD datePublished / <time datetime>），與 published_at_source 比較。
  （本程式把 FinMind 時間當台北時間來比）
  - 差距中位數 ≈ 0 小時 → FinMind 時間是台北時間，text_config.SOURCE_TZ = "Asia/Taipei"
  - 差距中位數 ≈ −8 小時 → FinMind 存的是 UTC，text_config.SOURCE_TZ = "UTC"（10/16 實測結果）
  - FinMind 時間比原文晚很多 → 是「收錄時間」，對前視偏誤反而安全；早很多才危險
執行：python verify_timestamps.py --n 40
"""
import argparse
import json
import re

import pandas as pd
import requests

PATTERNS = [
    r'<meta[^>]+(?:property|name)=["\'](?:article:published_time|og:published_time|pubdate|publishdate|date)["\'][^>]+content=["\']([^"\']+)',
    r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']article:published_time',
    r'"datePublished"\s*:\s*"([^"]+)"',
    r'<time[^>]+datetime=["\']([^"\']+)',
]


def page_time(html):
    for pat in PATTERNS:
        m = re.search(pat, html, flags=re.I)
        if m:
            ts = pd.to_datetime(m.group(1), errors="coerce", utc=False)
            if not pd.isna(ts):
                return ts, pat[:30]
    return pd.NaT, ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="data/raw/news.csv")
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--output", default="data/processed/timestamp_check.csv")
    args = ap.parse_args()
    df = pd.read_csv(args.input, dtype={"stock_id": str}, encoding="utf-8-sig")
    df = df[df["url"].astype(str).str.startswith("http")]
    sample = df.sample(min(args.n, len(df)), random_state=1)
    rows = []
    for _, r in sample.iterrows():
        rec = {"url": r["url"], "source": r.get("source", ""), "finmind_time": r["published_at_source"]}
        try:
            resp = requests.get(r["url"], timeout=20, headers={"User-Agent": "Mozilla/5.0"})
            ts, how = page_time(resp.text)
            rec.update(page_time=str(ts), how=how, http=resp.status_code)
            if not pd.isna(ts):
                page = ts.tz_convert("Asia/Taipei") if ts.tzinfo else ts.tz_localize("Asia/Taipei")
                fm = pd.Timestamp(r["published_at_source"]).tz_localize("Asia/Taipei")
                rec["finmind_minus_page_hours"] = round((fm - page).total_seconds() / 3600, 2)
                rec["page_had_timezone"] = ts.tzinfo is not None
        except Exception as e:
            rec["error"] = str(e)[:120]
        rows.append(rec)
        print(rec.get("finmind_minus_page_hours", rec.get("error", "無時間標記")), "|", str(r["title"])[:30])
    out = pd.DataFrame(rows)
    out.to_csv(args.output, index=False, encoding="utf-8-sig")
    d = out.get("finmind_minus_page_hours", pd.Series(dtype=float)).dropna()
    print(f"\n成功比對 {len(d)}/{len(out)} 篇；差距（FinMind − 原文，小時）中位數 {d.median() if len(d) else 'NA'}")
    if len(d):
        print("分布：", d.describe().round(2).to_dict())
        print("FinMind 比原文『早』超過 1 小時的篇數（危險，代表可能前視）：", int((d < -1).sum()))
        print("按來源：\n", out.groupby("source")["finmind_minus_page_hours"].median().round(2).to_string())


if __name__ == "__main__":
    main()

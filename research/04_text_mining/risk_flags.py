#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每日風險旗標：過去 5 個交易日內有 MOPS「處置／注意／交易異常」公告的股票。

依據：trial 6（README）處置／注意 n=489、g=−0.83%（5 日超額報酬）、placebo p=0.0015（2000 次；保守 0.0020），
      是 7 個登記類型中唯一通過 Bonferroni p < 0.0042 的。用途是「風險旗標」（避開／降權），不是加進 text_event_alpha。

規則：T 日的旗標只看 tradable_date ≤ T 的公告（tradable_date = T 日 08:30 前公告才算 T，fetch_mops 已對齊），
      且 T 與 tradable_date 相差 < WINDOW 個交易日（T−4 ～ T，含 T）。
輸出：stock_id, date, disposition_attention_flag（0/1）, last_subject, last_announce_time, n_announcements, flag_status
      flag_status = ok；資料取得失敗時 daily_run 輸出全 0 並標 unavailable（不是「安全」，是「不知道」）。
執行
  python risk_flags.py --as-of 2026-10-27 --universe universe/ai_candidates_104.csv
  python risk_flags.py --start 2026-01-01 --end 2026-10-16 --universe ...      # 歷史面板
"""
import argparse
from pathlib import Path

import pandas as pd

import text_time as TT

WINDOW = 5
FLAG_TYPE = "disposition_attention"
COLS = ["stock_id", "date", "disposition_attention_flag", "last_subject", "last_announce_time", "n_announcements",
        "flag_status"]


def build_flags(ann, cal, days, universe, window=WINDOW):
    a = ann[ann["mops_type"] == FLAG_TYPE].copy()
    a = a[a["tradable_date"].astype(str).str.match(r"\d{4}-\d{2}-\d{2}")]
    a["t"] = TT.td_index(a["tradable_date"], cal)
    a = a[a["t"] >= 0]
    a["announce_time_full"] = a["announce_date"].astype(str) + " " + a["announce_time"].astype(str)
    a = a.sort_values("announce_time_full")
    rows = []
    for d, T in zip(days, TT.td_index(days, cal)):
        act = a[(a["t"] <= T) & (T - a["t"] < window)]
        by = act.groupby("stock_id")
        last = by.tail(1).set_index("stock_id")
        cnt = by.size()
        for sid in universe:
            hit = sid in last.index
            rows.append({"stock_id": sid, "date": d.strftime("%Y-%m-%d"), "disposition_attention_flag": int(hit),
                         "last_subject": str(last.at[sid, "subject"]).replace("\r", "").replace("\n", " ") if hit else "",
                         "last_announce_time": last.at[sid, "announce_time_full"] if hit else "",
                         "n_announcements": int(cnt.get(sid, 0)), "flag_status": "ok"})
    return pd.DataFrame(rows, columns=COLS)


def unavailable(as_of, universe, reason):
    return pd.DataFrame({"stock_id": universe, "date": as_of, "disposition_attention_flag": 0, "last_subject": "",
                         "last_announce_time": "", "n_announcements": 0, "flag_status": f"unavailable|{reason}"})[COLS]


def main():
    ap = argparse.ArgumentParser(description="每日處置／注意風險旗標")
    ap.add_argument("--announcements", default="data/processed/mops_announcements.csv", help="fetch_mops.py 的公告表")
    ap.add_argument("--prices", default="data/raw/prices.csv")
    ap.add_argument("--extend-to", default="2026-12-31")
    ap.add_argument("--universe", default="universe/ai_candidates_104.csv")
    ap.add_argument("--as-of")
    ap.add_argument("--start")
    ap.add_argument("--end")
    ap.add_argument("--out-dir", default="data/processed")
    args = ap.parse_args()

    from universe import load_stock_list
    uni = load_stock_list(args.universe)
    ann = pd.read_csv(args.announcements, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    price_dates = pd.read_csv(args.prices, usecols=["date"])["date"] if Path(args.prices).exists() else None
    cal = TT.build_calendar(price_dates, extend_to=args.extend_to)
    if args.as_of:
        days = pd.DatetimeIndex([pd.Timestamp(args.as_of)])
        if TT.td_index(days, cal)[0] < 0:
            raise SystemExit(f"{args.as_of} 不是交易日")
    else:
        lo = pd.Timestamp(args.start) if args.start else cal[0]
        hi = pd.Timestamp(args.end) if args.end else cal[-1]
        days = cal[(cal >= lo) & (cal <= hi)]
    flags = build_flags(ann, cal, days, uni)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / (f"risk_flags_{args.as_of}.csv" if args.as_of else "risk_flags.csv")
    flags.to_csv(path, index=False, encoding="utf-8-sig")
    on = flags[flags["disposition_attention_flag"] == 1]
    print(f"已儲存 {path}：{len(days)} 個交易日 × {len(uni)} 檔，旗標 {len(on)} 列")
    if args.as_of and len(on):
        print(on[["stock_id", "last_announce_time", "last_subject"]].to_string(index=False))


if __name__ == "__main__":
    main()
